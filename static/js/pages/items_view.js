import { onHotkey } from '../helpers/hotkeys.js';
import { initScrollingTable } from '../helpers/scrolling_table.js';
import { initSearchPanel } from '../helpers/search_panel.js';
import { initDetailsToggle } from '../helpers/toggles.js';

initDetailsToggle();
initSearchPanel();

onHotkey('a', () => {
  window.location.href = '/add_item';
});

initScrollingTable(document.querySelector('.table-scroll'));
