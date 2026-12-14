let listening = false;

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
  });
}
