function isTypingTarget(el) {
  return el.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])');
}

// Single-key hotkeys: skipped while typing, during IME composition, or with a modifier held
// so browser shortcuts like Cmd+S are left alone
export function onHotkey(key, handler) {
  document.addEventListener('keydown', (e) => {
    if (e.key.toLowerCase() !== key || e.repeat || e.isComposing) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (isTypingTarget(e.target)) return;

    e.preventDefault();
    handler(e);
  });
}

export function blurOnEscape(container) {
  container.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || e.isComposing) return;
    if (!isTypingTarget(e.target)) return;

    e.target.blur();
  });
}
