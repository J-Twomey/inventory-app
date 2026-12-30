import { initAnalyticsHotkeys } from '../helpers/analytics_hotkeys.js';
import { barValues, color, hasSegmentAbove, stackedBarOptions } from '../helpers/bar_charts.js';

const { Chart } = window;

const form = document.getElementById('analytics-controls');
const includeFees = document.getElementById('include-fees');
const includeMisc = document.getElementById('include-misc');
const feesLegend = document.getElementById('fees-legend');
const showValues = document.getElementById('show-values');
const errorMessage = document.getElementById('analytics-error');

const feesDataset = {
  label: 'Grading fees',
  data: [],
  backgroundColor: color('--chart-fees'),
  borderRadius: 4,
  maxBarThickness: 40,
};

function createChart(canvas) {
  const isPurchases = canvas.dataset.series === 'purchases';
  return new Chart(canvas, {
    type: 'bar',
    plugins: [barValues],
    data: {
      labels: [],
      datasets: [
        {
          label: 'Purchases',
          data: [],
          borderColor: color('--surface'),
          // A gap between the two parts of a stacked bar
          borderWidth: (context) => (hasSegmentAbove(context) ? { top: 2 } : 0),
          backgroundColor: ({ raw }) => color(raw < 0 ? '--danger' : '--accent'),
          borderRadius: 4,
          maxBarThickness: 40,
        },
        ...(isPurchases ? [feesDataset] : []),
      ],
    },
    options: stackedBarOptions(),
  });
}

const charts = [...document.querySelectorAll('canvas[data-series]')].map((canvas) => ({
  series: canvas.dataset.series,
  chart: createChart(canvas),
}));

let pending = null;
let totals = null;

function profitLoss() {
  const values = includeFees.checked ? totals.profit_loss_after_fees : totals.profit_loss;
  return includeMisc.checked ? values.map((value, i) => value + totals.misc[i]) : values;
}

function renderCharts() {
  if (!totals) return;
  const withFees = includeFees.checked;
  feesLegend.hidden = !withFees;
  charts.forEach(({ series, chart }) => {
    chart.options.plugins.barValues.show = showValues.checked;
    chart.data.labels = totals.labels;
    chart.data.datasets[0].data = series === 'profit_loss' ? profitLoss() : totals[series];
    if (series === 'purchases') {
      chart.data.datasets[1].data = totals.grading_fees;
      chart.setDatasetVisibility(1, withFees);
    }
    chart.update();
  });
}

async function loadCharts() {
  if (!form.reportValidity()) return;

  // Aborting the previous request stops a slow, outdated response replacing a newer one
  pending?.abort();
  const request = new AbortController();
  pending = request;
  try {
    const params = new URLSearchParams(new FormData(form));
    const response = await fetch(`/analytics_data?${params}`, { signal: request.signal });
    if (!response.ok) throw new Error(`Loading analytics failed: ${response.status}`);
    totals = await response.json();
    renderCharts();
    errorMessage.hidden = true;
  } catch (err) {
    if (err.name === 'AbortError') return;
    errorMessage.hidden = false;
    console.error(err);
  }
}

form.addEventListener('change', (e) => {
  if ([showValues, includeFees, includeMisc].includes(e.target)) {
    renderCharts();
  } else {
    loadCharts();
  }
});
form.addEventListener('submit', (e) => {
  e.preventDefault();
  loadCharts();
});

initAnalyticsHotkeys(form);

// The canvas doesn't redraw by itself when the web font arrives
await document.fonts.ready;
loadCharts();
