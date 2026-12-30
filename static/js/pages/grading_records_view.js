import { onHotkey } from '../helpers/hotkeys.js';
import { initScrollingTable } from '../helpers/scrolling_table.js';
import { initSearchPanel } from '../helpers/search_panel.js';

initSearchPanel();

onHotkey('a', () => {
  window.location.href = '/add_submission';
});

initScrollingTable(document.querySelector('.table-scroll'));

document.addEventListener('DOMContentLoaded', () => {
  const params = new URLSearchParams(window.location.search);
  if (params.get('submitted') === '1') {
    localStorage.removeItem('submissionForm');
  }
});
