# Phase 10: Frontend Package, TypeScript, Vite & ESLint Scaffold
**Tier: FREE_128B**

## Goal
Initialize the `frontend/` React + TypeScript + Vite workspace with `dompurify`, Vitest + Testing Library, ESLint flat config, and `/api` + `/media` dev proxy.

## Context to Read (Batch in 1 Turn)
- `docs/00_INDEX.md` — Frontend directory layout and verification commands.

## Files to Create / Modify (Max 4)
- CREATE `frontend/package.json` — Dependencies and exact scripts (`dev`, `build`, `typecheck`, `lint`, `test`).
- CREATE `frontend/tsconfig.json` — Strict TypeScript config for React 18 + Vite + Vitest globals.
- CREATE `frontend/vite.config.ts` — Vite React plugin, dev proxy (`/api` & `/media` -> `http://127.0.0.1:8000`), and Vitest `jsdom` config.
- CREATE `frontend/eslint.config.js` — Flat ESLint config for `src/**/*.{ts,tsx}`.

## Do Not Touch (Guardrails)
- Do not modify any files under `backend/`.
- Do not install Tailwind, TipTap/ProseMirror, Redux, or extra UI component libraries.

## Implementation Steps
1. Create `frontend/package.json` (`"type": "module"`):
   - Dependencies: `react` (`^18.3.1`), `react-dom` (`^18.3.1`), `dompurify` (`^3.2.0`).
   - DevDependencies: `@types/react`, `@types/react-dom`, `@types/dompurify`, `@vitejs/plugin-react`, `typescript`, `vite`, `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/jest-dom`, `@testing-library/user-event`, `eslint`, `@eslint/js`, `typescript-eslint`, `eslint-plugin-react-hooks`.
   - Exact scripts: `"dev": "vite"`, `"build": "tsc --noEmit && vite build"`, `"typecheck": "tsc --noEmit"`, `"lint": "eslint src"`, `"test": "vitest run"`.
2. Create `frontend/tsconfig.json`:
   - Set `"target": "ES2022"`, `"lib": ["ES2022", "DOM", "DOM.Iterable"]`, `"strict": true`, `"jsx": "react-jsx"`, `"module": "ESNext"`, `"moduleResolution": "bundler"`, `"noEmit": true`, `"types": ["vitest/globals", "@testing-library/jest-dom"]`, `"include": ["src"]`.
3. Create `frontend/vite.config.ts`:
   - Add `@vitejs/plugin-react`.
   - Configure `server.proxy` mapping `"/api"` and `"/media"` to `"http://127.0.0.1:8000"`.
   - Configure `test: { environment: "jsdom", globals: true }`.
4. Create `frontend/eslint.config.js` using `@eslint/js` recommended, `typescript-eslint` recommended, and `eslint-plugin-react-hooks` rules for `**/*.{ts,tsx}`.
5. Run `cd frontend && npm install` to generate `node_modules` and `package-lock.json`.

## Acceptance Criteria
- [ ] `frontend/package.json` contains exact scripts: `typecheck`, `lint`, `test`, `build`.
- [ ] Vite proxies `/api` and `/media` to `http://127.0.0.1:8000` in dev mode.
- [ ] `npm install` completes cleanly with zero peer-dependency failures.
- [ ] No unrequested UI frameworks or state managers are installed.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check . && cd ../frontend && npm run test -- --passWithNoTests
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If `npm install` or verification fails twice with the same error, STOP and report the exact error output instead of retrying blindly.
