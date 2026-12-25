#!/usr/bin/env python3
"""run_phase_loop.py - consistent multi-model phase loop for C:\\APS\\prompts_repo.

Per phase (in specs/ order), the 4-call zero-duplication loop:
  1. slice   (FREE_128B)          collect verbatim file slices -> output/CONTEXT_SLICE.md (<=2,500 tok)
  2. build   (phase Tier)         implement only this phase's files (<=6,000 tok input)
  3. verify  (FREE_128B)          run cumulative test/lint commands -> compact PASS/FAIL JSON (<=250 tok)
  4. fix     (DEEPSEEK on FAIL)   FAIL_PACKET.json (last 25 error lines + failing diff, <=3,500 tok), re-test
Loop guard: 2 identical failure signatures -> stop, write output/escalation_phase_<N>.md.
Cost: every call -> output/cost_log.jsonl + .csv; roll-up -> output/cost_summary.json.
Hard DeepSeek cap (default $2.00): before every DeepSeek call, if
  max(logged_deepseek_usd, balance_delta_usd) + worst_case(next call) > cap
then the step falls back to FREE_128B (cap_hit=true) and the loop continues.
Notes: OKF capability cards (Kfir's okf-capabilities pattern) under agents-output/capabilities/.

Secrets: the DeepSeek key is read in memory from DEEPSEEK_API_KEY or C:\\APS\\deepseek.txt and is
never printed, logged, or written anywhere.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPECS = ROOT / "specs"
SOURCE = ROOT / "source"
OUTPUT = ROOT / "output"
OKF = ROOT / "agents-output" / "capabilities"
CONFIG_PATH = ROOT / "loop_config.json"
STATE_PATH = OUTPUT / "loop_state.json"
DEV_NOTES = OUTPUT / "DEV_NOTES.md"
COST_JSONL = OUTPUT / "cost_log.jsonl"
COST_CSV = OUTPUT / "cost_log.csv"
COST_SUMMARY = OUTPUT / "cost_summary.json"
DEEPSEEK_KEY_FILE = Path(r"C:\APS\deepseek.txt")
DEEPSEEK_BALANCE_URL = "https://api.deepseek.com/user/balance"

DEFAULT_CONFIG = {
    "free_128b": {
        "base_url": "http://127.0.0.1:8082",
        "model": "claude-sonnet-4-20250514",
        "_comment_model": "Claude alias routed by local FCC (127.0.0.1:8082) to the configured free model",
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-v4-pro",
    },
    "deepseek_pricing_usd_per_million": {
        "input_cache_miss": 1.00,
        "input_cache_hit": 0.10,
        "output": 4.00,
        "_comment": "Conservative placeholder rates. Set to your model's current DeepSeek prices.",
    },
    "max_deepseek_usd": 2.00,
    "max_output_tokens": {"slice": 3000, "build": 12000, "verify": 300, "fix": 8000},
    "input_token_caps": {"slice": 2500, "build": 6000, "verify": 1500, "fix": 3500},
    "command_timeout_sec": 900,
    "model_timeout_sec": 600,
}

BT = chr(96)
TIER_RE = re.compile(r"Tier:\s*\**\s*(DEEPSEEK|FREE_128B)", re.I)
PHASE_FILE_RE = re.compile(r"^(\d{2})_PHASE_.*\.md$", re.I)


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def est_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def clip_tokens(text: str, cap: int) -> str:
    if est_tokens(text) <= cap:
        return text
    return text[: cap * 4] + "\n...[truncated to token cap]...\n"


def read_text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def write_json(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG_PATH.exists():
        try:
            user = json.loads(read_text(CONFIG_PATH))
            for k, v in user.items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
        except ValueError as e:
            print("[warn] loop_config.json is invalid (" + str(e) + "); using defaults")
    return cfg


def append_dev_note(text: str) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if not DEV_NOTES.exists():
        DEV_NOTES.write_text(
            "# Development notes (phase loop)\n\n"
            "Appended by run_phase_loop.py after each phase. Knowledge is also captured as OKF\n"
            "capability cards in agents-output/capabilities/ (see .claude/skills/okf-capabilities/).\n\n",
            encoding="utf-8",
        )
    with DEV_NOTES.open("a", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n\n")


# ---------------------------------------------------------------- specs
def section(md: str, heading_prefix: str) -> str:
    out, on = [], False
    for ln in md.splitlines():
        if ln.startswith("## "):
            if on:
                break
            on = ln[3:].strip().lower().startswith(heading_prefix.lower())
            continue
        if on:
            out.append(ln)
    return "\n".join(out).strip()


def fenced_blocks(text: str) -> list:
    fence = BT * 3
    return [m.group(1).strip() for m in re.finditer(re.escape(fence) + r"[a-zA-Z]*\n(.*?)" + re.escape(fence), text, re.S)]


def parse_tier(md: str) -> tuple:
    for ln in md.splitlines()[:3]:
        m = TIER_RE.search(ln)
        if m:
            return m.group(1).upper(), True
    m = TIER_RE.search(md)
    if m:
        return m.group(1).upper(), True
    return "FREE_128B", False


def load_phases() -> tuple:
    if not SPECS.exists():
        return [], "specs folder not found: " + str(SPECS)
    index = SPECS / "00_INDEX.md"
    files = {p.name: p for p in SPECS.glob("*.md")}
    order = []
    if index.exists():
        for m in re.finditer(r"(\d{2}_PHASE_[A-Za-z0-9_]+\.md)", read_text(index)):
            if m.group(1) not in order:
                order.append(m.group(1))
    for name in sorted(files):
        if PHASE_FILE_RE.match(name) and name not in order:
            order.append(name)
    phases = []
    bq = re.escape(BT)
    for name in order:
        p = files.get(name)
        if not p:
            phases.append({"file": name, "missing": True})
            continue
        md = read_text(p)
        tier, tagged = parse_tier(md)
        num = int(PHASE_FILE_RE.match(name).group(1))
        ctx = re.findall(bq + r"([^" + BT + r"]+\.[A-Za-z0-9]+)" + bq, section(md, "Context to Read"))
        targets = re.findall(r"(?:CREATE|MODIFY|UPDATE|EDIT)\s+" + bq + r"([^" + BT + r"]+)" + bq,
                             section(md, "Files to Create"))
        ver = fenced_blocks(section(md, "Verification Commands"))
        cmd = ""
        if ver:
            cmd = " && ".join(l.strip() for l in ver[0].splitlines() if l.strip() and not l.strip().startswith("#"))
        first = md.splitlines()[0].lstrip("# ").strip() if md.strip() else name
        phases.append({
            "num": num, "file": name, "path": p, "title": first,
            "tier": tier, "tagged": tagged, "context": ctx, "targets": targets,
            "verify_cmd": cmd, "md": md, "missing": False,
        })
    if not phases:
        return [], "no phase files (NN_PHASE_*.md) found in " + str(SPECS)
    return phases, None


def resolve_context(ref: str):
    ref = ref.strip()
    while ref.startswith("./"):
        ref = ref[2:]
    cands = [ROOT / ref, SOURCE / ref]
    if ref.startswith("docs/"):
        cands += [SPECS / ref[5:], SOURCE / "docs" / ref[5:]]
    cands.append(SPECS / Path(ref).name)
    for c in cands:
        if c.is_file():
            return c
    return None


# ---------------------------------------------------------------- secrets / balance
def _deepseek_key():
    k = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if k:
        return k
    try:
        if DEEPSEEK_KEY_FILE.is_file():
            return DEEPSEEK_KEY_FILE.read_text(encoding="utf-8", errors="ignore").strip() or None
    except OSError:
        return None
    return None


def deepseek_balance() -> dict:
    """Numeric balance only. Never exposes the key."""
    key = _deepseek_key()
    if not key:
        return {"ok": False, "total": None, "currency": None, "error": "no DeepSeek key available"}
    req = urllib.request.Request(DEEPSEEK_BALANCE_URL,
                                 headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"ok": False, "total": None, "currency": None, "error": "HTTP " + str(e.code)}
    except Exception as e:
        return {"ok": False, "total": None, "currency": None, "error": type(e).__name__}
    finally:
        key = None
    infos = data.get("balance_infos") or []
    pick = next((b for b in infos if b.get("currency") == "USD"), infos[0] if infos else None)
    if not pick:
        return {"ok": False, "total": None, "currency": None, "error": "no balance_infos"}
    try:
        return {"ok": True, "total": float(pick.get("total_balance")), "currency": pick.get("currency"), "error": None}
    except (TypeError, ValueError):
        return {"ok": False, "total": None, "currency": pick.get("currency"), "error": "unparsable balance"}


# ---------------------------------------------------------------- cost ledger
CSV_FIELDS = ["timestamp", "phase", "step", "requested_tier", "model_tier", "model_name", "prompt_tokens",
              "cache_hit_tokens", "completion_tokens", "estimated_usd_cost", "cumulative_usd_cost",
              "cumulative_deepseek_usd", "cap_hit", "fallback_reason", "status"]


class Ledger:
    def __init__(self, cfg: dict, live: bool):
        self.cfg = cfg
        self.live = live
        self.cap = float(cfg.get("max_deepseek_usd", 2.0))
        self.entries = []
        if COST_JSONL.exists():
            for ln in read_text(COST_JSONL).splitlines():
                try:
                    self.entries.append(json.loads(ln))
                except ValueError:
                    pass
        self.summary = {}
        if COST_SUMMARY.exists():
            try:
                self.summary = json.loads(read_text(COST_SUMMARY))
            except ValueError:
                self.summary = {}
        bal = self.summary.get("deepseek_balance", {}) or {}
        self.initial_balance = bal.get("initial")
        self.current_balance = bal.get("current")
        self.balance_currency = bal.get("currency")
        self.cap_hit_any = bool(self.summary.get("cap_hit", False))

    def deepseek_logged(self) -> float:
        return round(sum(e.get("estimated_usd_cost", 0.0) for e in self.entries if e.get("model_tier") == "DEEPSEEK"), 6)

    def total_logged(self) -> float:
        return round(sum(e.get("estimated_usd_cost", 0.0) for e in self.entries), 6)

    def balance_delta(self):
        if self.initial_balance is None or self.current_balance is None:
            return None
        if self.balance_currency not in (None, "USD"):
            return None
        return round(max(0.0, self.initial_balance - self.current_balance), 6)

    def snapshot_balance(self, label: str):
        if not self.live:
            return None
        b = deepseek_balance()
        if b["ok"]:
            if self.initial_balance is None:
                self.initial_balance = b["total"]
            self.current_balance = b["total"]
            self.balance_currency = b["currency"]
            print("  [balance " + label + "] " + str(b["total"]) + " " + str(b["currency"]))
        else:
            print("  [balance " + label + "] unavailable (" + str(b["error"]) + ")")
        return b

    def price(self, prompt: int, cache_hit: int, completion: int) -> float:
        p = self.cfg["deepseek_pricing_usd_per_million"]
        miss = max(0, prompt - cache_hit)
        return round((miss * p["input_cache_miss"] + cache_hit * p["input_cache_hit"]
                      + completion * p["output"]) / 1e6, 6)

    def worst_case(self, step: str, input_tokens: int) -> float:
        p = self.cfg["deepseek_pricing_usd_per_million"]
        out = int(self.cfg["max_output_tokens"].get(step, 8000))
        return round((input_tokens * p["input_cache_miss"] + out * p["output"]) / 1e6, 6)

    def budget_check(self, step: str, input_tokens: int) -> tuple:
        if self.live:
            self.snapshot_balance("pre-deepseek-call")
        logged = self.deepseek_logged()
        delta = self.balance_delta()
        effective = max(logged, delta or 0.0)
        wc = self.worst_case(step, input_tokens)
        info = {"logged_deepseek_usd": logged, "balance_delta_usd": delta,
                "effective_spend_usd": round(effective, 6), "next_call_worst_case_usd": wc,
                "max_deepseek_usd": self.cap}
        return (effective + wc) <= self.cap + 1e-12, info

    def record(self, **e) -> dict:
        e.setdefault("timestamp", now_iso())
        e.setdefault("cap_hit", False)
        e.setdefault("fallback_reason", "")
        self.entries.append(e)
        e["cumulative_usd_cost"] = self.total_logged()
        e["cumulative_deepseek_usd"] = self.deepseek_logged()
        if e.get("cap_hit"):
            self.cap_hit_any = True
        OUTPUT.mkdir(parents=True, exist_ok=True)
        with COST_JSONL.open("a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
        new = not COST_CSV.exists()
        with COST_CSV.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerow(e)
        self.write_summary()
        return e

    def write_summary(self) -> None:
        phases, fallbacks = {}, 0
        split = {t: {"calls": 0, "prompt_tokens": 0, "cache_hit_tokens": 0, "completion_tokens": 0, "estimated_usd": 0.0}
                 for t in ("DEEPSEEK", "FREE_128B")}
        for e in self.entries:
            ph = str(e.get("phase", ""))
            d = phases.setdefault(ph, {"calls": 0, "deepseek_calls": 0, "free_128b_calls": 0, "prompt_tokens": 0,
                                       "completion_tokens": 0, "estimated_usd": 0.0, "cap_fallbacks": 0})
            t = e.get("model_tier", "FREE_128B")
            d["calls"] += 1
            d["deepseek_calls" if t == "DEEPSEEK" else "free_128b_calls"] += 1
            d["prompt_tokens"] += e.get("prompt_tokens", 0)
            d["completion_tokens"] += e.get("completion_tokens", 0)
            d["estimated_usd"] = round(d["estimated_usd"] + e.get("estimated_usd_cost", 0.0), 6)
            s = split.setdefault(t, {"calls": 0, "prompt_tokens": 0, "cache_hit_tokens": 0,
                                     "completion_tokens": 0, "estimated_usd": 0.0})
            s["calls"] += 1
            for k in ("prompt_tokens", "cache_hit_tokens", "completion_tokens"):
                s[k] += e.get(k, 0)
            s["estimated_usd"] = round(s["estimated_usd"] + e.get("estimated_usd_cost", 0.0), 6)
            if e.get("cap_hit"):
                d["cap_fallbacks"] += 1
                fallbacks += 1
        reason = ("deepseek_budget_cap_%.2f_usd" % self.cap) if self.cap_hit_any else ""
        self.summary = {
            "updated": now_iso(),
            "max_deepseek_usd": self.cap,
            "total_estimated_usd": self.total_logged(),
            "deepseek_logged_usd": self.deepseek_logged(),
            "deepseek_balance": {"initial": self.initial_balance, "current": self.current_balance,
                                 "currency": self.balance_currency, "delta_usd": self.balance_delta()},
            "cap_hit": self.cap_hit_any,
            "cap_fallbacks": fallbacks,
            "fallback_reason": reason,
            "by_tier": split,
            "by_phase": phases,
        }
        write_json(COST_SUMMARY, self.summary)


# ---------------------------------------------------------------- model calls
def http_json(url: str, body: dict, headers: dict, timeout: int) -> dict:
    h = {"Content-Type": "application/json"}
    h.update(headers)
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _fail(model, err):
    return {"error": err, "text": "", "prompt_tokens": 0, "cache_hit_tokens": 0, "completion_tokens": 0,
            "model_name": model}


def call_model(cfg: dict, tier: str, system: str, prompt: str, max_out: int) -> dict:
    timeout = int(cfg.get("model_timeout_sec", 600))
    if tier == "DEEPSEEK":
        m = cfg["deepseek"]
        key = _deepseek_key()
        if not key:
            return _fail(m["model"], "no DeepSeek key available")
        try:
            data = http_json(m["base_url"].rstrip("/") + "/chat/completions", {
                "model": m["model"], "max_tokens": max_out,
                "thinking": {"type": "disabled" if m.get("thinking", "disabled") == "disabled" else "enabled"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            }, {"Authorization": "Bearer " + key}, timeout)
        except urllib.error.HTTPError as e:
            return _fail(m["model"], "HTTP " + str(e.code))
        except Exception as e:
            return _fail(m["model"], type(e).__name__)
        finally:
            key = None
        u = data.get("usage", {}) or {}
        text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        return {"text": text, "prompt_tokens": int(u.get("prompt_tokens", est_tokens(system + prompt))),
                "cache_hit_tokens": int(u.get("prompt_cache_hit_tokens", 0) or 0),
                "completion_tokens": int(u.get("completion_tokens", est_tokens(text))),
                "model_name": data.get("model", m["model"]), "error": None}
    m = cfg["free_128b"]
    try:
        data = http_json(m["base_url"].rstrip("/") + "/v1/messages", {
            "model": m["model"], "max_tokens": max_out, "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }, {"x-api-key": "fcc-local", "anthropic-version": "2023-06-01"}, timeout)
    except urllib.error.HTTPError as e:
        return _fail(m["model"], "HTTP " + str(e.code))
    except Exception as e:
        return _fail(m["model"], type(e).__name__)
    text = "".join(b.get("text", "") for b in data.get("content", []) if isinstance(b, dict))
    u = data.get("usage", {}) or {}
    return {"text": text, "prompt_tokens": int(u.get("input_tokens", est_tokens(system + prompt))),
            "cache_hit_tokens": int(u.get("cache_read_input_tokens", 0) or 0),
            "completion_tokens": int(u.get("output_tokens", est_tokens(text))),
            "model_name": data.get("model", m["model"]), "error": None}


# ---------------------------------------------------------------- file protocol
# Tolerant: models sometimes omit the ">>>" after the path or after END FILE.
FILE_BLOCK_RE = re.compile(r"<<<FILE:[ \t]*([^\r\n]+?)[ \t]*(?:>>>)?[ \t]*\r?\n(.*?)\r?\n?[ \t]*<<<END[ _]FILE(?:>>>)?", re.S)


def norm_rel(rel: str) -> str:
    rel = rel.strip().strip(BT).replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return rel


def safe_target(rel: str):
    rel = norm_rel(rel)
    if not rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel) or ".." in Path(rel).parts:
        return None
    p = (SOURCE / rel).resolve()
    try:
        p.relative_to(SOURCE.resolve())
    except ValueError:
        return None
    return p


def apply_files(text: str, allowed: list, allow_existing_project: bool = False) -> list:
    allowed_norm = {norm_rel(a) for a in allowed}
    written = []
    for m in FILE_BLOCK_RE.finditer(text):
        rel = norm_rel(m.group(1))
        if allowed_norm and rel not in allowed_norm:
            existing = safe_target(rel)
            parts = Path(norm_rel(rel)).parts
            in_project = bool(parts) and parts[0] in ("backend", "frontend") and "__pycache__" not in parts
            if allow_existing_project and in_project and existing is not None and existing.is_file():
                print("    [fix] editing existing project file outside this phase's list: " + rel)
            else:
                print("    [skip] " + rel + " is outside this phase's file list")
                continue
        p = safe_target(rel)
        if p is None:
            print("    [skip] unsafe path " + rel)
            continue
        body = m.group(2)
        fence = re.match("^" + re.escape(BT * 3) + r"[a-zA-Z0-9_-]*\n(.*)\n" + re.escape(BT * 3) + "$", body, re.S)
        if fence:
            body = fence.group(1)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body.rstrip("\n") + "\n", encoding="utf-8")
        written.append(rel)
    return written


def snapshot_targets(targets: list) -> dict:
    snap = {}
    for t in targets:
        p = safe_target(t)
        snap[t] = read_text(p) if p and p.exists() else None
    return snap


def simple_diff(before: dict, targets: list, max_lines: int = 80) -> str:
    out = []
    for t in targets:
        p = safe_target(t)
        after = read_text(p) if p and p.exists() else ""
        b = before.get(t) or ""
        if b == after:
            continue
        out += list(difflib.unified_diff(b.splitlines(), after.splitlines(), "a/" + t, "b/" + t, lineterm="", n=2))
    return "\n".join(out[:max_lines])


# ---------------------------------------------------------------- verification
def run_verify(cmd: str, timeout: int) -> dict:
    if not cmd:
        return {"status": "FAIL", "exit_code": None, "output": "no verification command in phase file"}
    SOURCE.mkdir(parents=True, exist_ok=True)
    if os.name == "nt" and "NO_COLOR" not in cmd:
        cmd = "set NO_COLOR=1&& " + cmd
    shell = ["cmd", "/c", cmd] if os.name == "nt" else ["bash", "-c", cmd]
    # pytest/ruff are installed in user site-packages but their Scripts dir is not on PATH;
    # tools/bin holds pytest.bat / ruff.bat shims that call python -m.
    env = dict(os.environ)
    env["PATH"] = str(ROOT / "tools" / "bin") + os.pathsep + env.get("PATH", "")
    try:
        r = subprocess.run(shell, cwd=str(SOURCE), capture_output=True, text=True, timeout=timeout, env=env,
                           encoding="utf-8", errors="replace")
        out = (r.stdout or "") + ("\n" + r.stderr if r.stderr else "")
        out = ANSI_RE.sub("", out)
        return {"status": "PASS" if r.returncode == 0 else "FAIL", "exit_code": r.returncode, "output": out}
    except subprocess.TimeoutExpired:
        return {"status": "FAIL", "exit_code": None, "output": "verification timed out after %ss" % timeout}
    except OSError as e:
        return {"status": "FAIL", "exit_code": None, "output": "could not run verification: " + str(e)}


ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _tool_env() -> dict:
    env = dict(os.environ)
    env["NO_COLOR"] = "1"
    env["PATH"] = str(ROOT / "tools" / "bin") + os.pathsep + env.get("PATH", "")
    return env


def _run_quiet(args, cwd: Path, timeout: int = 300) -> None:
    try:
        subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="replace", env=_tool_env())
    except (OSError, subprocess.TimeoutExpired):
        pass


def ensure_test_paths() -> None:
    # Let tests import either app.* (root = backend) or backend.app.* (root = source).
    backend = SOURCE / "backend"
    if not backend.is_dir():
        return
    target = backend / "pyproject.toml"
    text = read_text(target) if target.exists() else ""
    root = SOURCE.resolve().as_posix()
    if target.exists() and "[tool.pytest" in text:
        if '".."' not in text and "'..'" not in text:
            lines = text.splitlines()
            out, inserted = [], False
            for ln in lines:
                if not inserted and ln.strip().startswith("pythonpath"):
                    out.append('pythonpath = [".", ".."]')
                    inserted = True
                    continue
                out.append(ln)
            if not inserted:
                idx = next(i for i, ln in enumerate(out) if ln.strip().startswith("[tool.pytest"))
                out.insert(idx + 1, 'pythonpath = [".", ".."]')
            target.write_text("\n".join(out) + "\n", encoding="utf-8")


def autofix_lint() -> list:
    # Mechanical lint cleanup before verify, so nits like import order never cost a model fix call.
    done = []
    backend = SOURCE / "backend"
    if backend.is_dir():
        py = sys.executable or "python"
        _run_quiet([py, "-m", "ruff", "check", "--fix", "."], backend)
        done.append("backend: ruff check --fix")
        cfg_txt = ""
        for name in ("pyproject.toml", "ruff.toml", ".ruff.toml"):
            f = backend / name
            if f.exists():
                cfg_txt += read_text(f)
        if "[tool.ruff" in cfg_txt or (backend / "ruff.toml").exists() or (backend / ".ruff.toml").exists():
            _run_quiet([py, "-m", "ruff", "format", "."], backend)
            done.append("backend: ruff format")
    frontend = SOURCE / "frontend"
    pkg = frontend / "package.json"
    if pkg.is_file() and (frontend / "node_modules").is_dir():
        try:
            scripts = (json.loads(read_text(pkg)) or {}).get("scripts", {}) or {}
        except ValueError:
            scripts = {}
        if "lint" in scripts:
            shell = ["cmd", "/c", "npm run lint -- --fix"] if os.name == "nt" else ["npm", "run", "lint", "--", "--fix"]
            _run_quiet(shell, frontend, timeout=600)
            done.append("frontend: npm run lint -- --fix")
    return done


REF_FILE_RE = re.compile(r"((?:[A-Za-z0-9_.\-]+[\\/])*[A-Za-z0-9_.\-]+\.(?:py|tsx|ts|jsx|js|toml|json|css|html|md))(?::\d+)?")


def referenced_files(output: str, targets: list) -> list:
    # Files named in the failure output (e.g. tests\test_db_config.py:92), resolved under source/.
    found = []
    for m in REF_FILE_RE.finditer(output or ""):
        raw = m.group(1).replace("\\", "/").lstrip("./")
        cands = [raw, "backend/" + raw, "frontend/" + raw]
        for t in targets:
            tn = norm_rel(t)
            if tn.endswith("/" + raw) or tn == raw:
                cands.insert(0, tn)
        for c in cands:
            p = safe_target(c)
            if p and p.is_file():
                rel = p.relative_to(SOURCE.resolve()).as_posix()
                if rel not in found:
                    found.append(rel)
                break
    return found


def failure_signature(output: str) -> str:
    output = ANSI_RE.sub("", output)
    lines = [ln for ln in output.splitlines() if re.search(r"error|fail|exception|assert", ln, re.I)]
    norm = "\n".join(lines[-25:] or output.splitlines()[-25:])
    norm = re.sub(r"0x[0-9a-fA-F]+|\b\d+(\.\d+)?s\b|line \d+|:\d+:", "#", norm)
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- OKF notes
def okf_record_phase(ph: dict, result: dict) -> None:
    OKF.mkdir(parents=True, exist_ok=True)
    n = "%02d" % ph["num"]
    title = ph["title"].split(":", 1)[-1].strip()
    q = BT
    files = result.get("files_written", [])
    body = [
        "---", "type: Capability", 'title: "Phase ' + n + ": " + title + '"',
        'description: "What phase ' + n + ' built, how it was verified, and which model tier did it."', "---", "",
        "# Overview", "",
        "Status: **" + result["status"] + "**. Assigned tier: " + q + ph["tier"] + q + ". Build tier used: "
        + q + str(result.get("build_tier")) + q + ".",
        "Recorded: " + now_iso() + ".", "",
        "# Interfaces and data", "",
        "- Spec: " + q + "specs/" + ph["file"] + q,
        "- Verification: " + q + ph["verify_cmd"] + q + " -> " + str(result.get("verify_status")),
        "- Fix attempts: " + str(result.get("fix_attempts", 0)), "",
        "# Open these files", "",
    ]
    body += ["- " + q + "source/" + f + q for f in files] or ["- (no files recorded)"]
    body += ["", "# Related", "", "- [index](index.md)", ""]
    (OKF / ("phase-" + n + ".md")).write_text("\n".join(body), encoding="utf-8")
    idx = ["# Capability index", "",
           "OKF bundle maintained by run_phase_loop.py (pattern: kfirs/portable-skill-factory, okf-capabilities).", ""]
    for c in sorted(OKF.glob("phase-*.md")):
        t = re.search(r'title:\s*"(.+)"', read_text(c))
        idx.append("- [" + (t.group(1) if t else c.stem) + "](" + c.name + ")")
    (OKF / "index.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    log = OKF / "CHANGELOG.md"
    if not log.exists():
        log.write_text("# Change log\n\n", encoding="utf-8")
    with log.open("a", encoding="utf-8") as f:
        f.write("- " + now_iso() + " phase " + n + " " + result["status"] + ": Wiki: phase-" + n
                + ".md updated; verify " + str(result.get("verify_status")) + "\n")


# ---------------------------------------------------------------- loop
class Loop:
    def __init__(self, cfg: dict, args):
        self.cfg = cfg
        self.args = args
        self.ledger = Ledger(cfg, live=not args.dry_run)
        self.state = {}
        if STATE_PATH.exists():
            try:
                self.state = json.loads(read_text(STATE_PATH))
            except ValueError:
                self.state = {}
        self.state.setdefault("phases", {})

    def save_state(self):
        self.state["updated"] = now_iso()
        write_json(STATE_PATH, self.state)

    def model_step(self, ph: dict, step: str, requested: str, system: str, prompt: str) -> dict:
        prompt = clip_tokens(prompt, self.cfg["input_token_caps"].get(step, 6000))
        in_tok = est_tokens(system + prompt)
        tier, cap_hit, reason, budget = requested, False, "", {}
        if requested == "DEEPSEEK":
            allowed, budget = self.ledger.budget_check(step, in_tok)
            if not allowed:
                tier, cap_hit = "FREE_128B", True
                reason = "deepseek_budget_cap_%.2f_usd" % self.ledger.cap
                print("    [cap] DeepSeek cap $%.2f would be exceeded (effective $%.4f + worst case $%.4f); "
                      "falling back to FREE_128B for %s" % (self.ledger.cap, budget["effective_spend_usd"],
                                                            budget["next_call_worst_case_usd"], step))
        res = call_model(self.cfg, tier, system, prompt, int(self.cfg["max_output_tokens"].get(step, 4000)))
        status = "ok" if not res.get("error") else "error: " + res["error"]
        cost = (self.ledger.price(res["prompt_tokens"], res["cache_hit_tokens"], res["completion_tokens"])
                if tier == "DEEPSEEK" and not res.get("error") else 0.0)
        self.ledger.record(phase="%02d" % ph["num"], step=step, requested_tier=requested, model_tier=tier,
                           model_name=res.get("model_name"), prompt_tokens=res["prompt_tokens"],
                           cache_hit_tokens=res["cache_hit_tokens"], completion_tokens=res["completion_tokens"],
                           estimated_usd_cost=cost, cap_hit=cap_hit, fallback_reason=reason, status=status,
                           budget=budget or None)
        if cap_hit:
            append_dev_note("- " + now_iso() + " phase %02d step %s: cap_hit: true, fallback_reason: \"%s\" - "
                            "step ran on FREE_128B." % (ph["num"], step, reason))
        if res.get("error"):
            print("    [error] %s call on %s failed: %s" % (step, tier, res["error"]))
        res["tier_used"] = tier
        return res

    def do_slice(self, ph: dict) -> str:
        parts, missing = [], []
        for ref in ph["context"]:
            p = resolve_context(ref)
            if p:
                parts.append("=== " + ref + " (" + p.relative_to(ROOT).as_posix() + ") ===\n" + read_text(p))
            else:
                missing.append(ref)
        raw = "\n\n".join(parts) if parts else "(no context files found)"
        if missing:
            raw += "\n\n(missing context files: " + ", ".join(missing) + ")"
        system = ("You collect verbatim file slices for a coding agent. Return only the verbatim excerpts relevant "
                  "to the phase goal, each prefixed by its file path. Do not summarize, rewrite, or add commentary.")
        prompt = "PHASE GOAL:\n" + section(ph["md"], "Goal") + "\n\nCONTEXT FILES:\n" + raw
        res = self.model_step(ph, "slice", "FREE_128B", system, prompt)
        text = res["text"].strip() if res.get("text") and not res.get("error") else raw
        text = clip_tokens(text, 2500)
        (OUTPUT / "CONTEXT_SLICE.md").write_text(text, encoding="utf-8")
        return text

    def do_build(self, ph: dict, slice_text: str) -> tuple:
        system = ("You implement exactly one phase. Create or modify ONLY the listed files. Output each file as\n"
                  "<<<FILE: relative/path>>>\n<full file content>\n<<<END FILE>>>\n"
                  "No explanations outside file blocks. Paths are relative to the source root.")
        prompt = (ph["md"] + "\n\n## CONTEXT SLICE\n" + slice_text + "\n\n## SHARED CONTRACT (SPEC_API.md)\n"
                  + clip_tokens(read_text(SPECS / "SPEC_API.md"), 2000) + "\n\n## CURRENT CONTENT OF TARGET FILES\n")
        for t in ph["targets"]:
            p = safe_target(t)
            prompt += "<<<FILE: " + t + ">>>\n" + (read_text(p) if p and p.exists() else "(new file)") + "\n<<<END FILE>>>\n"
        res = self.model_step(ph, "build", ph["tier"], system, prompt)
        written = apply_files(res.get("text", ""), ph["targets"])
        print("    build wrote: " + (", ".join(written) or "(nothing)"))
        return written, res["tier_used"]

    def do_verify(self, ph: dict) -> dict:
        ensure_test_paths()
        fixed = autofix_lint()
        if fixed:
            print("    [autofix] " + "; ".join(fixed))
        v = run_verify(ph["verify_cmd"], int(self.cfg["command_timeout_sec"]))
        missing = [tg for tg in ph["targets"] if not (safe_target(tg) and safe_target(tg).is_file())]
        if missing:
            # A phase cannot pass while files it must create are absent (e.g. build output was not written).
            v["status"] = "FAIL"
            v["output"] = (v.get("output") or "") + "\nERROR: required phase file(s) missing: " + ", ".join(missing) + "\n"
            print("    [missing] " + ", ".join(missing))
        tail = "\n".join(v["output"].splitlines()[-25:])
        v["tail40"] = "\n".join(v["output"].splitlines()[-40:])
        system = ('Summarize a test/lint run as compact JSON only: {"status":"PASS"|"FAIL","exit_code":N,'
                  '"failing":["short item"]}. Max 250 tokens.')
        prompt = ("COMMAND: " + ph["verify_cmd"] + "\nEXIT CODE: " + str(v["exit_code"])
                  + "\nLAST OUTPUT LINES:\n" + clip_tokens(tail, 1200))
        self.model_step(ph, "verify", "FREE_128B", system, prompt)
        failing = [ln.strip()[:160] for ln in tail.splitlines()
                   if re.search(r"FAILED|Error|error|assert", ln)][:5] if v["status"] == "FAIL" else []
        result = {"phase": "%02d" % ph["num"], "status": v["status"], "exit_code": v["exit_code"], "failing": failing}
        (OUTPUT / ("verify_phase_%02d.json" % ph["num"])).write_text(json.dumps(result, ensure_ascii=False),
                                                                     encoding="utf-8")
        v["tail"] = tail
        return v

    def do_fix(self, ph: dict, v: dict, before: dict, tier: str = "DEEPSEEK", fallback: bool = False) -> list:
        lines_n = 40 if fallback else 25
        tail = "\n".join((v.get("output") or v.get("tail") or "").splitlines()[-lines_n:])
        refs = referenced_files(v.get("output") or "", ph["targets"])
        packet = {"phase": "%02d" % ph["num"], "command": ph["verify_cmd"], "exit_code": v["exit_code"],
                  "last_error_lines": tail.splitlines(), "failing_diff": simple_diff(before, ph["targets"])}
        txt = json.dumps(packet, indent=1, ensure_ascii=False)
        (OUTPUT / "FAIL_PACKET.json").write_text(clip_tokens(txt, 3500), encoding="utf-8")
        system = ("You fix a failing phase. Diagnose from the failure packet and the failing files, and output the "
                  "full corrected content of only the files that must change, as\n<<<FILE: relative/path>>>\n"
                  "<content>\n<<<END FILE>>>\nPaths are relative to the source root. Keep all tests meaningful; "
                  "do not delete tests to make them pass. For lint errors, apply exactly what the lint message asks.")
        ref_txt = ""
        for r in refs:
            p = safe_target(r)
            if p and p.is_file():
                ref_txt += "<<<FILE: " + r + ">>>\n" + read_text(p) + "\n<<<END FILE>>>\n"
        current = ""
        for tg in ph["targets"]:
            if norm_rel(tg) in refs:
                continue
            p = safe_target(tg)
            current += "<<<FILE: " + tg + ">>>\n" + (read_text(p) if p and p.exists() else "(missing)") + "\n<<<END FILE>>>\n"
        prompt = ("FAIL_PACKET (last " + str(lines_n) + " output lines + diff):\n" + clip_tokens(txt, 1500)
                  + "\n\nFILES REFERENCED IN THE FAILURE OUTPUT (full contents):\n" + (ref_txt or "(none identified)")
                  + "\n\nOTHER CURRENT TARGET FILES:\n" + current)
        allowed = list(ph["targets"])
        for r in refs:
            if r not in [norm_rel(a) for a in allowed]:
                allowed.append(r)
        step = "fix"
        if fallback:
            # give the free model enough room for the full failing files
            caps = self.cfg["input_token_caps"]
            old_cap = caps.get("fix", 3500)
            caps["fix"] = max(old_cap, 12000)
            try:
                res = self.model_step(ph, step, "FREE_128B", system, prompt)
            finally:
                caps["fix"] = old_cap
        else:
            caps = self.cfg["input_token_caps"]
            old_cap = caps.get("fix", 3500)
            caps["fix"] = max(old_cap, 12000)
            try:
                res = self.model_step(ph, step, tier, system, prompt)
            finally:
                caps["fix"] = old_cap
        written = apply_files(res.get("text", ""), allowed, allow_existing_project=True)
        print("    fix (%s%s) wrote: %s" % (res.get("tier_used"), ", guard fallback" if fallback else "",
                                           ", ".join(written) or "(nothing)"))
        return written

    def escalate(self, ph: dict, v: dict, sig: str, count: int) -> None:
        n = "%02d" % ph["num"]
        fence = BT * 3
        p = OUTPUT / ("escalation_phase_" + n + ".md")
        p.write_text(
            "# Escalation: phase " + n + " (" + ph["file"] + ")\n\n"
            "- Time: " + now_iso() + "\n- Assigned tier: " + ph["tier"] + "\n- Failure signature: " + BT + sig + BT
            + " (seen " + str(count) + " times)\n- Command: " + BT + ph["verify_cmd"] + BT + "\n- Exit code: "
            + str(v["exit_code"]) + "\n\n## Last 40 output lines\n\n" + fence + "\n" + v.get("tail40", v["tail"]) + "\n" + fence
            + "\n\nLoop guard: the phase still failed after model fixes and one FREE_128B fallback fix. Marked PARTIAL_ESCALATED; the loop continued with the next phase.\n",
            encoding="utf-8")
        print("    [guard] identical failure repeated; wrote " + str(p.relative_to(ROOT)))

    def run_phase(self, ph: dict) -> str:
        n = "%02d" % ph["num"]
        print("\n== Phase " + n + ": " + ph["title"] + "  [Tier: " + ph["tier"]
              + ("" if ph["tagged"] else " (default)") + "]")
        self.ledger.snapshot_balance("pre-phase " + n)
        st = self.state["phases"].setdefault(n, {"status": "OPEN"})
        st.setdefault("signatures", {})
        st["status"] = "IN_PROGRESS"
        self.save_state()
        before = snapshot_targets(ph["targets"])
        print("  1. slice  (FREE_128B)")
        slice_text = self.do_slice(ph)
        print("  2. build  (" + ph["tier"] + ")")
        written, build_tier = self.do_build(ph, slice_text)
        all_written = list(written)
        print("  3. verify (FREE_128B; commands run locally, exit code decides PASS/FAIL)")
        v = self.do_verify(ph)
        print("    verify: " + v["status"])
        fixes = 0
        fallback_used = False
        while v["status"] == "FAIL":
            sig = failure_signature(v["output"])
            st["signatures"][sig] = st["signatures"].get(sig, 0) + 1
            self.save_state()
            repeated = st["signatures"][sig] >= 2
            if repeated or fixes >= 3:
                if not fallback_used:
                    fallback_used = True
                    print("    [guard] repeated/unresolved failure; one fallback fix on FREE_128B")
                    all_written += [w for w in self.do_fix(ph, v, before, fallback=True) if w not in all_written]
                    print("     re-test")
                    v = self.do_verify(ph)
                    print("    verify: " + v["status"])
                    continue
                self.escalate(ph, v, sig, st["signatures"][sig])
                st["status"] = "PARTIAL_ESCALATED"
                self.save_state()
                self.ledger.snapshot_balance("post-phase " + n)
                self.ledger.write_summary()
                okf_record_phase(ph, {"status": "PARTIAL_ESCALATED", "build_tier": build_tier, "verify_status": "FAIL",
                                      "files_written": all_written, "fix_attempts": fixes})
                append_dev_note("## Phase " + n + " - PARTIAL_ESCALATED (" + now_iso() + ")\n- Tier: " + ph["tier"]
                                + "; still failing after fixes and one FREE_128B fallback. See output/escalation_phase_"
                                + n + ".md. Loop continued with the next phase.")
                print("  -> phase " + n + " PARTIAL_ESCALATED; advancing to next phase")
                return "PARTIAL_ESCALATED"
            fixes += 1
            print("  4. fix    (DEEPSEEK) attempt %d, signature %s" % (fixes, sig))
            all_written += [w for w in self.do_fix(ph, v, before) if w not in all_written]
            print("     re-test")
            v = self.do_verify(ph)
            print("    verify: " + v["status"])
        st["status"] = "CLOSED"
        self.save_state()
        self.ledger.snapshot_balance("post-phase " + n)
        self.ledger.write_summary()
        okf_record_phase(ph, {"status": "CLOSED", "build_tier": build_tier, "verify_status": "PASS",
                              "files_written": all_written, "fix_attempts": fixes})
        append_dev_note("## Phase " + n + " - CLOSED (" + now_iso() + ")\n- " + ph["title"] + "\n- Tier: "
                        + ph["tier"] + " (build ran on " + str(build_tier) + "); fix attempts: " + str(fixes)
                        + "\n- Files: " + (", ".join(all_written) or "(none recorded)")
                        + "\n- Verify: PASS (" + BT + ph["verify_cmd"] + BT + ")\n- Wiki: phase-" + n + ".md updated")
        print("  -> phase " + n + " CLOSED")
        return "CLOSED"


def write_final_report(loop, phases: list) -> None:
    sts = loop.state.get("phases", {})
    summ = {}
    try:
        summ = json.loads(read_text(COST_SUMMARY))
    except Exception:
        summ = {}
    bal = summ.get("deepseek_balance", {}) or {}
    lines = ["# Final report - prompts_repo phase loop", "", "- Finished: " + now_iso(),
             "- DeepSeek cap: $%.2f; cap hit: %s; cap fallbacks: %s" % (
                 float(loop.cfg.get("max_deepseek_usd", 2.0)), summ.get("cap_hit"), summ.get("cap_fallbacks")),
             "- DeepSeek estimated spend: $%.4f; balance delta: $%s (initial %s, current %s %s)" % (
                 float(summ.get("deepseek_logged_usd") or 0), bal.get("delta_usd"), bal.get("initial"),
                 bal.get("current"), bal.get("currency") or ""),
             "", "| Phase | Title | Tier | Status |", "| --- | --- | --- | --- |"]
    counts = {}
    for ph in phases:
        if ph.get("missing"):
            continue
        n = "%02d" % ph["num"]
        s = (sts.get(n) or {}).get("status", "NOT_RUN")
        counts[s] = counts.get(s, 0) + 1
        lines.append("| " + n + " | " + ph["title"].replace("|", "/") + " | " + ph["tier"] + " | " + s + " |")
    lines += ["", "Totals: " + ", ".join("%s=%d" % kv for kv in sorted(counts.items())), ""]
    partial = [n for n, s in sts.items() if (s or {}).get("status") in ("PARTIAL_ESCALATED", "ESCALATED")]
    if partial:
        lines.append("Phases needing review: " + ", ".join(sorted(partial)) + " (see output/escalation_phase_NN.md).")
    (OUTPUT / "FINAL_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- dry run
def dry_run(cfg: dict, phases: list, cap: float) -> int:
    print("DRY RUN - no model calls, no balance API calls, nothing written.\n")
    print("specs: " + str(SPECS))
    print("index: " + ("found" if (SPECS / "00_INDEX.md").exists() else "missing (phases ordered by file name)"))
    print("\n%-6s%-11s%-10s%-11s%-9s%s" % ("Phase", "Tier", "Tag", "Build", "Targets", "Verify command"))
    counts = {"DEEPSEEK": 0, "FREE_128B": 0}
    problems = 0
    for ph in phases:
        if ph.get("missing"):
            print("?     MISSING " + ph["file"] + " (listed in index)")
            problems += 1
            continue
        counts[ph["tier"]] += 1
        print("%-6s%-11s%-10s%-11s%-9s%s" % ("%02d" % ph["num"], ph["tier"], "tagged" if ph["tagged"] else "default",
                                           ph["tier"], len(ph["targets"]), ph["verify_cmd"] or "(none)"))
        if not ph["verify_cmd"]:
            problems += 1
    print("\nPhases: %d | DEEPSEEK: %d | FREE_128B: %d" % (sum(counts.values()), counts["DEEPSEEK"], counts["FREE_128B"]))
    print("\nPer-phase call plan (zero-duplication):")
    print("  1. slice   FREE_128B    input <= 2,500 tok -> output/CONTEXT_SLICE.md")
    print("  2. build   <phase tier> input <= 6,000 tok -> only this phase's files in source/")
    print("  3. verify  FREE_128B    input <= 1,500 tok -> compact PASS/FAIL JSON <= 250 tok")
    print("  4. fix     DEEPSEEK     only on FAIL; FAIL_PACKET.json <= 3,500 tok, then re-test")
    print("  guard: 2 identical failure signatures -> output/escalation_phase_<N>.md and stop")
    p = cfg["deepseek_pricing_usd_per_million"]
    led = Ledger(cfg, live=False)
    print("\nDeepSeek hard cap: --max-deepseek-usd %.2f (default 2.00)" % cap)
    print("  pricing USD/1M: cache miss %s, cache hit %s, output %s" % (p["input_cache_miss"], p["input_cache_hit"], p["output"]))
    for step in ("build", "fix"):
        wc = led.worst_case(step, cfg["input_token_caps"][step])
        print("  worst case per DeepSeek %s call: $%.4f (%s in + %s out)" % (
            step, wc, cfg["input_token_caps"][step], cfg["max_output_tokens"][step]))
    print("  rule: before every DeepSeek call, effective = max(logged DeepSeek USD, live balance delta USD);")
    print("        if effective + next-call worst case > cap -> that step runs on FREE_128B, cap_hit=true,")
    print('        fallback_reason="deepseek_budget_cap_%.2f_usd" in cost_log, cost_summary, DEV_NOTES; loop continues.' % cap)
    print("\nModels: FREE_128B -> " + cfg["free_128b"]["model"] + " via " + cfg["free_128b"]["base_url"]
          + " (local FCC); DEEPSEEK -> " + cfg["deepseek"]["model"] + " via " + cfg["deepseek"]["base_url"])
    print("Balance: live runs snapshot GET https://api.deepseek.com/user/balance before/after each phase and "
          "before each DeepSeek call (numeric balance only; key never shown). Skipped in dry run.")
    if led.entries:
        print("Logged DeepSeek spend so far: $%.4f; cap_hit=%s" % (led.deepseek_logged(), led.cap_hit_any))
    if STATE_PATH.exists():
        try:
            st = json.loads(read_text(STATE_PATH)).get("phases", {})
            closed = sorted(k for k, v in st.items() if v.get("status") == "CLOSED")
            print("State: %d phase(s) already CLOSED: %s" % (len(closed), ", ".join(closed) or "-"))
        except ValueError:
            pass
    print("\nDry run OK." if not problems else "\nDry run finished with %d problem(s)." % problems)
    return 0 if not problems else 1


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description="Consistent multi-model phase loop (DeepSeek vs FREE_128B).")
    ap.add_argument("--dry-run", action="store_true", help="show phase routing, tiers, and the budget cap; no API calls")
    ap.add_argument("--check-balance", action="store_true", help="print the numeric DeepSeek balance only")
    ap.add_argument("--max-deepseek-usd", type=float, default=None, help="hard DeepSeek spend cap (default 2.00)")
    ap.add_argument("--only", type=int, default=None, help="run only this phase number")
    ap.add_argument("--from-phase", type=int, default=None, help="start from this phase number")
    ap.add_argument("--rerun-closed", action="store_true", help="also run phases already CLOSED or ESCALATED")
    ap.add_argument("--reset-state", action="store_true", help="forget loop_state.json progress (keeps cost logs)")
    args = ap.parse_args()

    cfg = load_config()
    if args.max_deepseek_usd is not None:
        cfg["max_deepseek_usd"] = args.max_deepseek_usd
    OUTPUT.mkdir(parents=True, exist_ok=True)

    if args.check_balance:
        if args.dry_run:
            print("--check-balance skipped in --dry-run (no API calls).")
            return 0
        b = deepseek_balance()
        if b["ok"]:
            print("DeepSeek balance: " + str(b["total"]) + " " + str(b["currency"]))
            led = Ledger(cfg, live=False)
            if led.initial_balance is None:
                led.initial_balance = b["total"]
            led.current_balance, led.balance_currency = b["total"], b["currency"]
            led.write_summary()
            return 0
        print("DeepSeek balance unavailable: " + str(b["error"]))
        return 2

    phases, err = load_phases()
    if err:
        print("[specs] " + err + ".")
        print("Copy 00_INDEX.md and the NN_PHASE_*.md files into specs/ and run again.")
        return 0 if args.dry_run else 1

    if args.dry_run:
        return dry_run(cfg, phases, float(cfg["max_deepseek_usd"]))

    if args.reset_state and STATE_PATH.exists():
        STATE_PATH.unlink()
    loop = Loop(cfg, args)
    if args.reset_state:
        loop.state = {"phases": {}}
    SOURCE.mkdir(parents=True, exist_ok=True)
    for extra in ("SPEC_API.md", "00_INDEX.md"):
        src = SPECS / extra
        if src.exists():
            (SOURCE / "docs").mkdir(parents=True, exist_ok=True)
            (SOURCE / "docs" / extra).write_text(read_text(src), encoding="utf-8")

    for ph in phases:
        if ph.get("missing"):
            print("[skip] " + ph["file"] + " listed in index but missing")
            continue
        n = "%02d" % ph["num"]
        if args.only is not None and ph["num"] != args.only:
            continue
        if args.from_phase is not None and ph["num"] < args.from_phase:
            continue
        st = loop.state["phases"].get(n, {})
        if st.get("status") == "CLOSED" and not args.rerun_closed:
            print("== Phase " + n + ": already CLOSED, skipping")
            continue
        if st.get("status") in ("ESCALATED", "PARTIAL_ESCALATED") and not args.rerun_closed:
            print("== Phase " + n + ": " + st.get("status") + " earlier, skipping (use --rerun-closed to retry)")
            continue
        try:
            loop.run_phase(ph)
        except Exception as e:  # keep going unattended
            print("  [error] phase " + n + " crashed: " + type(e).__name__ + ": " + str(e)[:300])
            loop.state["phases"].setdefault(n, {})["status"] = "PARTIAL_ESCALATED"
            loop.save_state()
    loop.ledger.write_summary()
    write_final_report(loop, phases)
    print("\nAll requested phases processed. See output/FINAL_REPORT.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
