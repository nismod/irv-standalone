import { atom } from 'jotai';

import { dataParamOptionsState, dataParamState } from '@nismod/irv-lib/state/data-params';
import type { ModelScenario } from '@nismod/irv-lib/model-scenarios/scenarios';
import type { Ops } from '@nismod/irv-lib/recoil/state-effects/types';
import { damageScenarioState } from 'data-layers/networks/state/damage-scenarios';
import {
  matchRasterScenario,
  resolveRasterScenario,
  rasterReturnPeriodKey,
  rasterReturnPeriodOptions,
} from 'data-layers/hazards/raster-scenario';

import { hazardDomainState, type HazardDomains } from 'data-layers/hazards/state/domains';
import { hazardSelectionState } from 'data-layers/hazards/state/data-selection';
import { networksStyleState } from 'data-layers/networks/state/data-selection';

export const showDamagesState = atom((get) => get(networksStyleState) === 'damages');

export const activeDamageHazardState = atom((get) =>
  get(showDamagesState) ? get(damageScenarioState).selectedHazard : null,
);

export const damageScenarioSyncState = atom((get) => {
  return { scenario: get(damageScenarioState).result, hazardDomains: get(hazardDomainState) };
});

export const damageRasterReturnPeriodState = atom((get) => {
  const { result } = get(damageScenarioState);
  if (!result) return null;
  const hazard = result.hazard;
  const config = get(hazardDomainState)?.[hazard];
  if (!config || !get(hazardSelectionState(hazard))) return null;
  const key = rasterReturnPeriodKey(config);
  if (!key) return null;
  const current = Object.fromEntries(
    Object.keys(config.paramDefaults).map((param) => [
      param,
      get(dataParamState({ group: hazard, param })),
    ]),
  );
  const value = current[key];
  const options = rasterReturnPeriodOptions(current, config);
  return typeof value === 'number' && options.includes(value) ? { value, options } : null;
});

export const damageSourceStateEffect = (
  { get, set }: Pick<Ops, 'get' | 'set'>,
  {
    scenario,
    hazardDomains,
  }: { scenario: ModelScenario | null; hazardDomains: HazardDomains | null },
) => {
  Object.entries(hazardDomains ?? {}).forEach(([group, groupConfig]) => {
    if (scenario?.hazard !== group || !groupConfig) {
      set(hazardSelectionState(group), false);
      return;
    }
    const names = Object.keys(groupConfig.paramDefaults);
    const current = Object.fromEntries(
      names.map((param) => [
        param,
        get(dataParamState({ group, param })) ?? groupConfig.paramDefaults[param],
      ]),
    );
    const { linked, desired } = matchRasterScenario(scenario.parameters, groupConfig);
    const resolved = linked && resolveRasterScenario(current, desired, groupConfig);
    if (!resolved) {
      set(hazardSelectionState(group), false);
      return;
    }
    const [params, options] = resolved;
    names.forEach((param) => {
      set(dataParamState({ group, param }), params[param]);
      set(dataParamOptionsState({ group, param }), options[param]);
    });
    set(hazardSelectionState(group), true);
  });
};
