import { blurOnEscape, onHotkey } from './hotkeys.js';

export function initSearchPanel() {
  const searchPanel = document.getElementById('search-panel');
  onHotkey('s', () => {
    searchPanel.open = !searchPanel.open;
  });
  blurOnEscape(searchPanel);

  // Chrome can reopen the panel on reload; reset it to the server-rendered state
  window.addEventListener('pageshow', () => {
    searchPanel.open = searchPanel.dataset.defaultOpen === 'true';
  });

  onHotkey('r', () => {
    document.getElementById('search-reset').click();
  });
}
