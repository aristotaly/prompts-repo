import { useEffect, useRef } from "react";

export interface KeyboardShortcutOptions {
  searchInputRef?: React.RefObject<HTMLInputElement | null> | null;
  onFlushSave?: () => void;
  /** Alias for onFlushSave. */
  onSave?: () => void;
  onNewCard?: () => void;
  onClose?: () => void;
}

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) return true;
  if (target instanceof HTMLSelectElement) return true;
  if (target.isContentEditable) return true;
  const editable = target.closest("[contenteditable]");
  return !!editable && editable.getAttribute("contenteditable") !== "false";
}

function findSearchInput(ref?: React.RefObject<HTMLInputElement | null> | null): HTMLInputElement | null {
  if (ref?.current) return ref.current;
  return document.querySelector<HTMLInputElement>(
    'input[aria-label="Search"], input[data-testid="search"], input[type="search"]'
  );
}

export function useKeyboardShortcuts(options: KeyboardShortcutOptions) {
  const optionsRef = useRef(options);
  optionsRef.current = options;

  useEffect(() => {
    function onKeydown(e: KeyboardEvent) {
      const { searchInputRef, onFlushSave, onSave, onNewCard, onClose } = optionsRef.current;
      const typing = isTypingTarget(e.target);

      if (e.key === "s" && (e.metaKey || e.ctrlKey)) {
        // Cmd/Ctrl+S is a save shortcut; while typing in a field the dialog
        // itself handles it, so don't double-trigger here.
        if (typing) return;
        e.preventDefault();
        (onFlushSave ?? onSave)?.();
        return;
      }

      if (typing || e.metaKey || e.ctrlKey || e.altKey) return;

      if (e.key === "/") {
        e.preventDefault();
        findSearchInput(searchInputRef)?.focus();
        return;
      }

      if (e.key === "n") {
        e.preventDefault();
        onNewCard?.();
        return;
      }

      if (e.key === "Escape") {
        onClose?.();
      }
    }

    window.addEventListener("keydown", onKeydown);
    return () => window.removeEventListener("keydown", onKeydown);
  }, []);
}

export default useKeyboardShortcuts;
