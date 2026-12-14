import { damageQuantileFields, damageQuantileLabel } from 'data-layers/assets/damage-quantiles';

const ranges = [
  { lower: 'damage_q05', upper: 'damage_q95', opacity: 0.25 },
  { lower: 'damage_q25', upper: 'damage_q75', opacity: 0.7 },
];

export function damageQuantileRanges(title: string) {
  return ranges.map(({ lower, upper, opacity }) => ({
    transform: [
      {
        filter: {
          and: [
            { field: lower, valid: true },
            { field: upper, valid: true },
          ],
        },
      },
    ],
    mark: { type: 'errorbar', ticks: true, opacity },
    encoding: {
      y: { field: lower, type: 'quantitative', title },
      y2: { field: upper },
    },
  }));
}

export function damageQuantileTooltips(title: string) {
  return damageQuantileFields.map((field) => ({
    field,
    type: 'quantitative',
    format: ',.3r',
    title: `${title} (${damageQuantileLabel(field)})`,
  }));
}
