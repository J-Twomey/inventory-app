import { isFormField, onHotkey } from './hotkeys.js';

// The panel is looked up on each event because the item lookup dialog replaces it with every search
const getPanel = () => document.getElementById('search-panel');

export function initSearchPanel() {
  onHotkey('s', () => {
    const panel = getPanel();
    if (panel) panel.open = !panel.open;
  });

  onHotkey('r', () => {
    document.getElementById('search-reset')?.click();
  });

  // The panel covers the page beneath it, so clicking away or pressing Escape dismisses it
  document.addEventListener('click', (e) => {
    const panel = getPanel();
    if (panel && !panel.contains(e.target)) panel.open = false;
  });
  document.addEventListener('keydown', (e) => {
    const panel = getPanel();
    if (e.key !== 'Escape' || e.isComposing || !panel?.open) return;

    // Stops Escape from also closing a dialog the panel is in
    e.preventDefault();
    if (isFormField(e.target)) {
      e.target.blur();
    } else {
      panel.open = false;
    }
  });

  // Chrome can reopen the panel on reload; it should always start closed
  window.addEventListener('pageshow', () => {
    const panel = getPanel();
    if (panel) panel.open = false;
  });
}
