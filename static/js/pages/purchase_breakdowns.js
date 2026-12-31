import {
  barValueYen,
  color,
  createBarValues,
  stackedBarOptions,
  yen,
} from '../helpers/bar_charts.js';
import { onHotkey } from '../helpers/hotkeys.js';

const { Chart } = window;

const controls = document.getElementById('breakdown-controls');
const purchases = JSON.parse(document.getElementById('purchases').textContent);

const isAmount = () => controls.elements.unit.value === 'amount';
const formatCount = (count) => count.toLocaleString('en-US');

function createOptions() {
  const options = stackedBarOptions();
  const { x, y } = options.scales;
  const formatYenTick = y.ticks.callback;
  x.ticks.autoSkip = false;
  y.ticks.precision = 0;
  y.ticks.callback = (value) => (isAmount() ? formatYenTick(value) : formatCount(value));
  options.plugins.tooltip.callbacks = {
    label: ({ raw }) =>
      isAmount() ? yen.format(raw) : `${formatCount(raw)} ${raw === 1 ? 'purchase' : 'purchases'}`,
  };
  return options;
}

function createChart(canvas) {
  const bars = purchases[canvas.dataset.series];
  return new Chart(canvas, {
    type: 'bar',
    plugins: [
      createBarValues((value) => (isAmount() ? barValueYen.format(value) : formatCount(value))),
    ],
    data: {
      labels: bars.map(({ label }) => label),
      datasets: [
        {
          data: [],
          backgroundColor: bars.map(({ key }) => color(key ? `--era-${key}` : '--accent')),
          borderRadius: 4,
          maxBarThickness: 40,
        },
      ],
    },
    options: createOptions(),
  });
}

// The canvas doesn't redraw by itself when the web font arrives
await document.fonts.ready;
const charts = [...document.querySelectorAll('canvas[data-series]')].map((canvas) => ({
  bars: purchases[canvas.dataset.series],
  chart: createChart(canvas),
}));

function renderCharts() {
  const unit = controls.elements.unit.value;
  document.querySelectorAll('.unit-title').forEach((title) => {
    title.textContent = isAmount() ? 'Yen Spent' : 'Number of Purchases';
  });
  charts.forEach(({ bars, chart }) => {
    chart.data.datasets[0].data = bars.map((bar) => bar[unit]);
    chart.update();
  });
}

controls.addEventListener('change', renderCharts);
onHotkey('y', () => controls.querySelector('input[name="unit"]:not(:checked)').click());
renderCharts();
