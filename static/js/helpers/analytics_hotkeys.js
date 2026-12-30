import { blurOnEscape, onHotkey } from './hotkeys.js';

const CLICK_HOTKEYS = {
  y: 'input[name="period"][value="year"]',
  q: 'input[name="period"][value="quarter"]',
  m: 'input[name="period"][value="month"]',
  g: '#include-fees',
  i: '#include-misc',
  v: '#show-values',
};

// Resetting a form doesn't fire a change event by itself
function resetControls(form) {
  form.reset();
  form.dispatchEvent(new Event('change'));
}

// Only the controls present in the form get a hotkey, so a page can leave some of them out
export function initAnalyticsHotkeys(form) {
  Object.entries(CLICK_HOTKEYS).forEach(([key, selector]) => {
    const input = form.querySelector(selector);
    if (input) onHotkey(key, () => input.click());
  });

  const columns = form.querySelector('input[name="columns"]');
  if (columns) {
    onHotkey('n', () => {
      columns.focus();
      columns.select();
    });
    // Enter submits the form, but only when the number is valid
    form.addEventListener('submit', () => columns.blur());
  }

  onHotkey('r', () => resetControls(form));
  blurOnEscape(form);
}
