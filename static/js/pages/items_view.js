import { blurOnEscape, onHotkey } from '../helpers/hotkeys.js';
import { initDetailsToggle } from '../helpers/toggles.js';

initDetailsToggle();

const searchPanel = document.getElementById('search-panel');
onHotkey('s', () => {
  searchPanel.open = !searchPanel.open;
});
blurOnEscape(searchPanel);

// Chrome can reopen the panel on reload; reset it to the server-rendered state
window.addEventListener('pageshow', () => {
  searchPanel.open = searchPanel.dataset.defaultOpen === 'true';
});

onHotkey('a', () => {
  window.location.href = '/add_item';
});

onHotkey('r', () => {
  document.getElementById('search-reset').click();
});
