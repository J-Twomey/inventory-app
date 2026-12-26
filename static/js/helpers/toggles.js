let listening = false;

// The panel's content is fetched from data-src the first time it opens
async function loadDetails(row) {
  const cell = row.cells[0];
  const { src } = row.dataset;
  delete row.dataset.src;
  cell.innerHTML = '<div class="details-inner muted">Loading…</div>';
  try {
    const response = await fetch(src);
    if (!response.ok) throw new Error(`Loading ${src} failed: ${response.status}`);
    cell.innerHTML = await response.text();
  } catch (err) {
    row.dataset.src = src;
    cell.innerHTML =
      '<div class="details-inner muted">Couldn’t load details. Close and reopen to retry.</div>';
    console.error(err);
  }
}

// Delegated so rows swapped in later (e.g. the item lookup dialog's search results) still work
export function initDetailsToggle() {
  if (listening) return;
  listening = true;

  document.addEventListener('click', (e) => {
    const btn = e.target.closest('.details-btn');
    if (!btn) return;

    const row = document.getElementById(`details-${btn.dataset.itemId}`);
    if (!row) return;

    const opening = row.style.display === 'none';
    row.style.display = opening ? 'table-row' : 'none';
    btn.classList.toggle('active', opening);
    btn.setAttribute('aria-expanded', String(opening));
    if (opening && row.dataset.src) loadDetails(row);
  });
}
