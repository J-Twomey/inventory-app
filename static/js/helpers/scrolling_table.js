// For pages laid out with main.viewport-fit, where the table is the only thing that scrolls

// Fetch the next chunk of rows once the table is within this many pixels of its bottom, so rows
// are usually in place before they come into view
const LOAD_AHEAD_PX = 1500;

// Wheel input anywhere on the page scrolls the table, unless the page itself can scroll that
// way (e.g. in a window too short for the page's minimum height)
function forwardWheelToTable(tableScroll) {
  document.addEventListener(
    'wheel',
    (e) => {
      if (e.ctrlKey || tableScroll.contains(e.target)) return;
      if (e.target.closest('.search-popover')) return;
      const page = document.scrollingElement;
      const pageCanScroll =
        e.deltaY < 0 ? page.scrollTop > 0 : page.scrollTop + page.clientHeight < page.scrollHeight;
      if (pageCanScroll) return;

      e.preventDefault();
      tableScroll.scrollBy({ top: e.deltaY, left: e.deltaX });
    },
    { passive: false },
  );
}

// The server marks the tbody with data-next-url while more rows exist; each chunk's response
// carries the following chunk's URL in its X-Next-Url header
function loadRowsOnScroll(tableScroll) {
  const tbody = tableScroll.querySelector('tbody');
  let loading = false;

  const nearBottom = () =>
    tableScroll.scrollHeight - tableScroll.scrollTop - tableScroll.clientHeight < LOAD_AHEAD_PX;

  async function loadMoreRows() {
    const { nextUrl } = tbody.dataset;
    if (loading || !nextUrl) return;

    loading = true;
    try {
      const response = await fetch(nextUrl);
      if (!response.ok) throw new Error(`Loading ${nextUrl} failed: ${response.status}`);

      tbody.insertAdjacentHTML('beforeend', await response.text());
      const next = response.headers.get('X-Next-Url');
      if (next) {
        tbody.dataset.nextUrl = next;
      } else {
        delete tbody.dataset.nextUrl;
      }
    } catch (err) {
      console.error(err);
      return;
    } finally {
      loading = false;
    }
    if (nearBottom()) loadMoreRows();
  }

  tableScroll.addEventListener('scroll', () => {
    if (nearBottom()) loadMoreRows();
  });
  if (nearBottom()) loadMoreRows();
}

export function initScrollingTable(tableScroll) {
  forwardWheelToTable(tableScroll);
  loadRowsOnScroll(tableScroll);
}
