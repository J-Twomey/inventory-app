import {
  VALUE_FONT_SIZE,
  barValues,
  color,
  hasSegmentAbove,
  stackedBarOptions,
  theme,
  yen,
} from '../helpers/bar_charts.js';

const { Chart } = window;

const controls = document.getElementById('breakdown-controls');
const { labels, eras } = JSON.parse(document.getElementById('era-purchases').textContent);

const yearTotals = labels.map((_, year) =>
  eras.reduce((sum, { purchases }) => sum + purchases[year], 0),
);
const toPercentages = (purchases) =>
  purchases.map((amount, year) => (yearTotals[year] ? (100 * amount) / yearTotals[year] : 0));

const isPercent = () => controls.elements.unit.value === 'percent';

const MIN_LABELLED_HEIGHT = 16;
const DARK_FILLS = ['non_tcg', 'modern', 'foreign', 'group'];

// Blocks too short for the text are left without a label
const blockPercentages = {
  id: 'blockPercentages',
  afterDatasetsDraw(chart) {
    if (!isPercent()) return;

    const { ctx } = chart;
    ctx.save();
    ctx.font = `600 ${VALUE_FONT_SIZE}px ${theme.fontFamily}`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    chart.data.datasets.forEach(({ data }, i) => {
      ctx.fillStyle = DARK_FILLS.includes(eras[i].key) ? '#fff' : color('--ink');
      chart.getDatasetMeta(i).data.forEach(({ x, y, base }, year) => {
        if (base - y < MIN_LABELLED_HEIGHT) return;
        ctx.fillText(`${Math.round(data[year])}%`, x, (y + base) / 2);
      });
    });
    ctx.restore();
  },
};

const options = stackedBarOptions();
const formatYenTick = options.scales.y.ticks.callback;
options.scales.y.ticks.callback = (value) => (isPercent() ? `${value}%` : formatYenTick(value));
Object.assign(options.plugins.tooltip, {
  displayColors: true,
  boxPadding: 4,
  filter: ({ raw }) => raw !== 0,
  // Same order as the stack, top to bottom
  itemSort: (a, b) => b.datasetIndex - a.datasetIndex,
  callbacks: {
    label: ({ dataset, raw }) =>
      `${dataset.label}: ${isPercent() ? `${raw.toFixed(1)}%` : yen.format(raw)}`,
    footer: ([{ dataIndex }]) => `Total: ${yen.format(yearTotals[dataIndex])}`,
  },
});

// The canvas doesn't redraw by itself when the web font arrives
await document.fonts.ready;
const chart = new Chart(document.getElementById('era-chart'), {
  type: 'bar',
  plugins: [barValues, blockPercentages],
  data: {
    labels,
    datasets: eras.map(({ key, label }) => ({
      label,
      data: [],
      backgroundColor: color(`--era-${key}`),
      borderColor: color('--surface'),
      borderWidth: (context) => (hasSegmentAbove(context) ? { top: 2 } : 0),
      borderRadius: (context) => (hasSegmentAbove(context) ? 0 : 4),
      maxBarThickness: 90,
    })),
  },
  options,
});

function renderChart() {
  const percent = isPercent();
  chart.data.datasets.forEach((dataset, i) => {
    const { purchases } = eras[i];
    dataset.data = percent ? toPercentages(purchases) : purchases;
  });
  chart.options.scales.y.max = percent ? 100 : undefined;
  chart.options.plugins.barValues.show = !percent;
  chart.update();
}

controls.addEventListener('change', renderChart);
renderChart();
