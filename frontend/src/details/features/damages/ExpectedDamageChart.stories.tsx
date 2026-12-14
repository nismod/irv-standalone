import type { Meta, StoryObj } from '@storybook/react-vite';
import { ExpectedDamageChart } from './ExpectedDamageChart';
import { expectedDamageDimensions, parameterField, parameterNames } from './chart-parameters';
import { parameterLabel } from './parameter-labels';
import { damageQuantileFields } from 'data-layers/assets/damage-quantiles';
import {
  expectedDamageRows,
  gwlSlrParameters,
  rcpYearParameters,
  singleParameters,
} from './damage-story-fixtures';

function chartArgs(scenarios: Record<string, unknown>[]) {
  const table = expectedDamageRows(scenarios);
  const { x, series } = expectedDamageDimensions(table);
  return {
    data: { table },
    field: 'damage_q50',
    quantiles: true,
    field_title: 'EAD (J$)',
    xField: x ? parameterField(x) : 'hazard',
    xTitle: x ? parameterLabel(x) : null,
    seriesField: series ? parameterField(series) : undefined,
    seriesTitle: series ? parameterLabel(series) : null,
    tooltipFields: parameterNames(table).map(parameterField),
    width: 400,
    height: 240,
    actions: false,
    renderer: 'svg',
  };
}

const meta = {
  title: 'Details/Features/Damages/ExpectedDamageChart',
  component: ExpectedDamageChart,
  args: chartArgs(rcpYearParameters),
} satisfies Meta<typeof ExpectedDamageChart>;
export default meta;
type Story = StoryObj<typeof meta>;

export const RCPAndYear: Story = {};
export const GWLAndSLR: Story = { args: chartArgs(gwlSlrParameters) };
export const SingleParameter: Story = { args: chartArgs(singleParameters) };
export const EconomicLosses: Story = {
  args: {
    ...chartArgs(rcpYearParameters),
    field: 'eael_mean',
    quantiles: false,
    field_min: 'eael_amin',
    field_max: 'eael_amax',
    field_title: 'EAEL (J$/day)',
  },
};
export const Unestimated: Story = {
  args: {
    ...chartArgs(singleParameters),
    data: {
      table: expectedDamageRows(singleParameters).map((row, index) => ({
        ...row,
        ...(index === 1 && Object.fromEntries(damageQuantileFields.map((field) => [field, null]))),
      })),
    },
  },
};
