import { StateEffect } from '@nismod/irv-lib/recoil/state-effects/types';
import { damageSourceState } from '@nismod/irv-lib/state/damage-map';
import { hazardSelectionState } from 'data-layers/hazards/state/data-selection';
import { hazardsUIOrderState } from 'data-layers/hazards/state/metadata';

export const networksStyleStateEffect: StateEffect<string> = ({ get, set }, style) => {
  if (style === 'damages') {
    const hazardsUIOrder = get(hazardsUIOrderState);
    const visibleHazard = hazardsUIOrder.find((hazard) => get(hazardSelectionState(hazard)));
    set(damageSourceState, visibleHazard ?? get(damageSourceState));
  }
};
