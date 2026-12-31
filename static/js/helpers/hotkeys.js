export function isFormField(el) {
  return el.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])');
}

// Checkboxes and radio buttons keep focus after a click, but letters do nothing in them
function isTypingTarget(el) {
  return isFormField(el) && !el.matches('input[type="checkbox"], input[type="radio"]');
}

// Single-key hotkeys: skipped while typing, during IME composition, or with a modifier held
// so browser shortcuts like Cmd+S are left alone
export function onHotkey(key, handler) {
  document.addEventListener('keydown', (e) => {
    if (e.key.toLowerCase() !== key || e.repeat || e.isComposing) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (isTypingTarget(e.target)) return;

    e.preventDefault();
    handler();
  });
}

export function blurOnEscape(container) {
  container.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || e.isComposing) return;
    if (!isFormField(e.target)) return;

    e.target.blur();
  });
}
