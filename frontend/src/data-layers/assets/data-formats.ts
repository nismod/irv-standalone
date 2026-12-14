import { FieldSpec, FormatConfig } from '@nismod/irv-lib/data-map/view-layers';
import { isNullish, numFormat, numFormatFinancial, paren } from '@nismod/irv-lib/helpers';
import startCase from 'lodash/startCase';
import { damageQuantileLabel } from './damage-quantiles';

type HazardsMetadata = Record<string, { label: string }>;

function getSourceLabel(
  fieldDimensions: FieldSpec['fieldDimensions'],
  hazardsMetadata: HazardsMetadata,
) {
  const hazard = fieldDimensions.hazard;
  return typeof hazard === 'string' ? (hazardsMetadata[hazard]?.label ?? hazard) : undefined;
}

function getDamageLabel(field: string, source?: string) {
  const statistic = damageQuantileLabel(field);
  const label = statistic
    ? 'Direct Damages'
    : field === 'eael_mean'
      ? 'Economic Losses'
      : undefined;
  const context = [source, statistic].filter(Boolean).join(', ');
  return label && (context ? `${label} (${context})` : label);
}

function formatDamageValue(value: number, { unit }: FieldSpec) {
  if (isNullish(value)) return value;

  return numFormatFinancial(value, unit);
}

const DAMAGES_EXPECTED_LEGEND_FORMAT: FormatConfig = {
  getDataLabel: ({ field }) => getDamageLabel(field),
  getValueFormatted: formatDamageValue,
};

// ===== ADAPTATIONS FORMAT =====

const adaptationFieldLabels = {
  avoided_ead_mean: 'Avoided Direct Damages',
  avoided_eael_mean: 'Avoided Economic Losses',
  adaptation_cost: 'Adaptation Cost',
  cost_benefit_ratio: 'Cost Benefit Ratio',
};

function getAdaptationFieldLabel(field: string) {
  return adaptationFieldLabels[field] || startCase(field);
}

function formatAdaptationValue(value: number, { field, unit }: FieldSpec) {
  if (isNullish(value)) return value;

  if (field === 'cost_benefit_ratio') {
    return `${numFormat(value)}x`;
  }

  return numFormatFinancial(value, unit);
}

const ADAPTATION_DEFAULT_FORMAT: FormatConfig<number> = {
  getDataLabel: (colorField) => {
    return `${getAdaptationFieldLabel(colorField.field)} ${paren(
      String(colorField.fieldDimensions.adaptation_name),
    )}`;
  },
  getValueFormatted: formatAdaptationValue,
};

const ADAPTATION_LEGEND_FORMAT: FormatConfig = {
  getDataLabel: ({ field }) => getAdaptationFieldLabel(field),
  getValueFormatted: formatAdaptationValue,
};

// ==== ALL FORMATS ====

type FormatTarget = 'legend' | 'default';

export function createAssetDataFormats(
  hazardsMetadata: HazardsMetadata,
): Record<string, Record<FormatTarget, FormatConfig>> {
  return {
    damages_expected: {
      default: {
        getDataLabel: (colorField) => {
          const sourceLabel = getSourceLabel(colorField.fieldDimensions, hazardsMetadata);
          return getDamageLabel(colorField.field, sourceLabel);
        },
        getValueFormatted: formatDamageValue,
      },
      legend: DAMAGES_EXPECTED_LEGEND_FORMAT,
    },
    adaptation: {
      default: ADAPTATION_DEFAULT_FORMAT,
      legend: ADAPTATION_LEGEND_FORMAT,
    },
  };
}

export function getAssetDataFormats(
  fieldSpec: FieldSpec,
  hazardsMetadata: HazardsMetadata,
): FormatConfig {
  const dataFormats = createAssetDataFormats(hazardsMetadata);
  return dataFormats[fieldSpec.fieldGroup].default;
}

export function getAssetLegendDataFormats(
  fieldSpec: FieldSpec,
  hazardsMetadata: HazardsMetadata,
): FormatConfig {
  const dataFormats = createAssetDataFormats(hazardsMetadata);
  return dataFormats[fieldSpec.fieldGroup].legend;
}
