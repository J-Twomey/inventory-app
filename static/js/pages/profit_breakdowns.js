import { color, createBarValues, stackedBarOptions, yen } from '../helpers/bar_charts.js';

const { Chart } = window;

const eras = JSON.parse(document.getElementById('era-profits').textContent);

const options = stackedBarOptions();
delete options.scales.x.ticks.callback;
options.scales.y.ticks.callback = (value) => `${value}%`;
options.plugins.tooltip.callbacks = {
  label: ({ raw }) => `Average profit: ${raw.toFixed(1)}%`,
  afterLabel: ({ dataIndex }) => {
    const { net_jpy: net, total_cost: cost, num_sold: sold } = eras[dataIndex];
    return [`Net profit: ${yen.format(net)}`, `Total cost: ${yen.format(cost)}`, `Sold items: ${sold}`];
  },
  footer: () => '',
};

// The canvas doesn't redraw by itself when the web font arrives
await document.fonts.ready;
new Chart(document.getElementById('era-chart'), {
  type: 'bar',
  plugins: [createBarValues((value) => `${Math.round(value)}%`)],
  data: {
    labels: eras.map(({ label }) => label),
    datasets: [
      {
        label: 'Average profit',
        data: eras.map(({ percent }) => percent),
        backgroundColor: eras.map(({ key }) => color(`--era-${key}`)),
        borderRadius: 4,
        maxBarThickness: 90,
      },
    ],
  },
  options,
});
