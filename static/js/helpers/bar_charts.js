const { Chart } = window;

export const theme = getComputedStyle(document.body);
export const color = (name) => theme.getPropertyValue(name).trim();

export const yen = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'JPY' });
const shortYen = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'JPY',
  notation: 'compact',
  maximumFractionDigits: 2,
});

export const barValueYen = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'JPY',
  notation: 'compact',
  maximumSignificantDigits: 3,
});

Chart.defaults.font.family = theme.fontFamily;
Chart.defaults.font.size = 13;
Chart.defaults.color = color('--muted');

export const VALUE_FONT_SIZE = 12;
const VALUE_GAP = 5;
const WIDEST_VALUE = 48;
const Y_AXIS_WIDTH = 70;

// Values are drawn sideways when the columns are too narrow for them, and left out when the
// columns are narrower than the text is tall
function valueLayout(chart) {
  if (!chart.options.plugins.barValues.show) return 'hidden';
  const columnWidth = (chart.width - Y_AXIS_WIDTH) / Math.max(chart.data.labels.length, 1);
  if (columnWidth >= WIDEST_VALUE) return 'horizontal';
  return columnWidth >= VALUE_FONT_SIZE ? 'vertical' : 'hidden';
}

const visibleDatasets = (chart) =>
  chart.data.datasets.filter((_, i) => chart.isDatasetVisible(i));

const columnTotal = (chart, column) =>
  visibleDatasets(chart).reduce((sum, { data }) => sum + data[column], 0);

export const createBarValues = (format) => ({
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
      ctx.fillText(format(value), 0, 0);
      ctx.restore();
    });
    ctx.restore();
  },
});

export const barValues = createBarValues(barValueYen.format);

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

export const hasSegmentAbove = ({ chart, datasetIndex, dataIndex }) =>
  chart.data.datasets.some(
    ({ data }, i) => i > datasetIndex && chart.isDatasetVisible(i) && data[dataIndex] > 0,
  );

export function stackedBarOptions() {
  return {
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
      barValues: { show: true },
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
  };
}
