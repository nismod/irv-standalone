import { truthyKeys } from '@nismod/irv-lib/helpers';
import { StateEffect } from '@nismod/irv-lib/recoil/state-effects/types';
import { damageSourceState } from '@nismod/irv-lib/state/damage-map';
import { getHazardSelectionAggregate } from 'data-layers/hazards/state/data-selection';
import { hazardsUIOrderState } from 'data-layers/hazards/state/metadata';

export const networksStyleStateEffect: StateEffect<string> = ({ get, set }, style) => {
  if (style === 'damages') {
    const hazardsUIOrder = get(hazardsUIOrderState);
    const hazardSelection = getHazardSelectionAggregate({ get }, hazardsUIOrder);
    const visibleHazards = truthyKeys(hazardSelection);
    const defaultDamageSource = visibleHazards.length ? visibleHazards : 'all';

    set(damageSourceState, defaultDamageSource);
  }
};
