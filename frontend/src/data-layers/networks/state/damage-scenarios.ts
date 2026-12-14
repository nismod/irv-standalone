import { atom } from 'jotai';
import { FieldSpec } from '@nismod/irv-lib/data-map/view-layers';
import { mapViewConfig } from '@nismod/irv-lib/state/map-view/map-view-config';
import { damageSourceState, damageTypeState } from '@nismod/irv-lib/state/damage-map';
import {
  modelParametersState,
  scenarioCatalogState,
  scenarioQueryKey,
} from '@nismod/irv-lib/model-scenarios/state';
import {
  scenarioDimensions,
  scenariosForHazard,
  selectResult,
} from '@nismod/irv-lib/model-scenarios/scenarios';
import { selectedNetworkLayerIdsState } from './data-selection';
import { hazardsMetadataState } from 'data-layers/hazards/state/metadata';
import { type DamageQuantile, defaultDamageQuantile } from 'data-layers/assets/damage-quantiles';

export const damageQuantileState = atom<DamageQuantile>(defaultDamageQuantile);

export const damageScenarioCatalogState = atom((get) =>
  get(
    scenarioCatalogState(
      scenarioQueryKey('damages_expected', { layer: get(selectedNetworkLayerIdsState) }),
    ),
  ),
);

export const damageScenarioState = atom((get) => {
  const catalog = get(damageScenarioCatalogState);
  const metadata = get(hazardsMetadataState);
  const available = catalog?.rows.filter((row) => metadata[row.hazard]?.has_access !== false) ?? [];
  const hazards = [...new Set(available.map((row) => row.hazard))];
  const requested = get(damageSourceState);
  const selectedHazard = requested
    ? (hazards.find((hazard) => hazard === requested) ?? null)
    : (hazards[0] ?? null);
  const rows = scenariosForHazard(available, selectedHazard);
  const result = selectResult(rows, get(modelParametersState('damages_expected')));
  return { catalog, hazards, selectedHazard, rows, result };
});

export const damagesFieldState = atom<FieldSpec | null>((get) => {
  const { result } = get(damageScenarioState);
  if (!result) return null;
  const damageType = get(damageTypeState);

  return {
    fieldGroup: 'damages_expected',
    fieldDimensions: scenarioDimensions(result),
    field: damageType === 'direct' ? get(damageQuantileState) : 'eael_mean',
    unit: `${get(mapViewConfig).app.currency}${damageType === 'direct' ? '' : '/day'}`,
  };
});
