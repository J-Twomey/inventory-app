import { initAnalyticsHotkeys } from '../helpers/analytics_hotkeys.js';

const { Chart } = window;

const form = document.getElementById('analytics-controls');
const includeFees = document.getElementById('include-fees');
const includeMisc = document.getElementById('include-misc');
const feesLegend = document.getElementById('fees-legend');
const showValues = document.getElementById('show-values');
const errorMessage = document.getElementById('analytics-error');

const theme = getComputedStyle(document.body);
const color = (name) => theme.getPropertyValue(name).trim();

const yen = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'JPY' });
const shortYen = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'JPY',
  notation: 'compact',
  maximumFractionDigits: 2,
});

const barValueYen = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'JPY',
  notation: 'compact',
  maximumSignificantDigits: 3,
});

Chart.defaults.font.family = theme.fontFamily;
Chart.defaults.font.size = 13;
Chart.defaults.color = color('--muted');

const VALUE_FONT_SIZE = 12;
const VALUE_GAP = 5;
const WIDEST_VALUE = 48;
const Y_AXIS_WIDTH = 70;

// Values are drawn sideways when the columns are too narrow for them, and left out when the
// columns are narrower than the text is tall
function valueLayout(chart) {
  if (!showValues.checked) return 'hidden';
  const columnWidth = (chart.width - Y_AXIS_WIDTH) / Math.max(chart.data.labels.length, 1);
  if (columnWidth >= WIDEST_VALUE) return 'horizontal';
  return columnWidth >= VALUE_FONT_SIZE ? 'vertical' : 'hidden';
}

const visibleDatasets = (chart) =>
  chart.data.datasets.filter((_, i) => chart.isDatasetVisible(i));

const columnTotal = (chart, column) =>
  visibleDatasets(chart).reduce((sum, { data }) => sum + data[column], 0);

const barValues = {
  id: 'barValues',
  afterDatasetsDraw(chart) {
    const layout = valueLayout(chart);
    if (layout === 'hidden') return;

    const { ctx } = chart;
    ctx.save();
    ctx.font = `600 ${VALUE_FONT_SIZE}px ${theme.fontFamily}`;
    ctx.fillStyle = color('--ink');
    // The last visible dataset is the top of the stack
    chart.getDatasetMeta(visibleDatasets(chart).length - 1).data.forEach((bar, i) => {
      const value = columnTotal(chart, i);
      if (value === 0) return;
      const isLoss = value < 0;
      ctx.save();
      ctx.translate(bar.x, bar.y + (isLoss ? VALUE_GAP : -VALUE_GAP));
      if (layout === 'vertical') {
        ctx.rotate(-Math.PI / 2);
        ctx.textAlign = isLoss ? 'right' : 'left';
        ctx.textBaseline = 'middle';
      } else {
        ctx.textAlign = 'center';
        ctx.textBaseline = isLoss ? 'top' : 'bottom';
      }
      ctx.fillText(barValueYen.format(value), 0, 0);
      ctx.restore();
    });
    ctx.restore();
  },
};

const VALUE_HEADROOM = { hidden: 0, horizontal: 20, vertical: 52 };
const X_AXIS_HEIGHT = 45;

// Extends the y axis past the longest bars, by the pixels their values take up
function makeRoomForValues(scale) {
  const { chart } = scale;
  const share = VALUE_HEADROOM[valueLayout(chart)] / (chart.height - X_AXIS_HEIGHT);
  const above = scale.max > 0 ? share : 0;
  const below = scale.min < 0 ? share : 0;
  const range = (scale.max - scale.min) / (1 - above - below);
  scale.max += range * above;
  scale.min -= range * below;
}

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
          borderWidth: ({ chart, dataIndex }) =>
            chart.isDatasetVisible(1) && chart.data.datasets[1].data[dataIndex] > 0
              ? { top: 2 }
              : 0,
          backgroundColor: ({ raw }) => color(raw < 0 ? '--danger' : '--accent'),
          borderRadius: 4,
          maxBarThickness: 40,
        },
        ...(isPurchases ? [feesDataset] : []),
      ],
    },
    options: {
      maintainAspectRatio: false,
      animation: matchMedia('(prefers-reduced-motion: reduce)').matches ? false : { duration: 400 },
      interaction: { mode: 'index', intersect: false },
      scales: {
        x: {
          stacked: true,
          grid: { display: false },
          ticks: {
            maxRotation: 0,
            // An array is drawn one entry per line: 'Jan 2026' puts the year under the month
            callback(value) {
              return this.getLabelForValue(value).split(' ');
            },
          },
        },
        y: {
          stacked: true,
          afterDataLimits: makeRoomForValues,
          border: { display: false },
          grid: { color: ({ tick }) => color(tick?.value === 0 ? '--muted' : '--hover') },
          ticks: { maxTicksLimit: 7, callback: (value) => shortYen.format(value) },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          displayColors: false,
          backgroundColor: color('--ink'),
          padding: 10,
          callbacks: {
            label: ({ chart, dataset, raw }) =>
              visibleDatasets(chart).length > 1
                ? `${dataset.label}: ${yen.format(raw)}`
                : yen.format(raw),
            footer: ([{ chart, dataIndex }]) =>
              visibleDatasets(chart).length > 1
                ? `Total: ${yen.format(columnTotal(chart, dataIndex))}`
                : '',
          },
        },
      },
    },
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
