import { atom } from 'jotai';

import { damageSourceState } from '@nismod/irv-lib/state/damage-map';
import { showDamagesState } from 'app/state/damage-mapping/damage-map';

import { hazardsMapOrderState, hazardsMetadataState } from './metadata';
import { getHazardSelectionAggregate } from './data-selection';

export const hazardVisibilityState = atom((get) => {
  if (get(showDamagesState)) {
    const selectedDamageSource = get(damageSourceState);
    const metadata = get(hazardsMetadataState);
    const hazards = get(hazardsMapOrderState).filter(
      (hazard) => selectedDamageSource === 'all' || selectedDamageSource.includes(hazard),
    );
    return getHazardSelectionAggregate(
      { get },
      hazards.filter((hazard) => metadata[hazard]?.has_access),
    );
  } else {
    const hazardsMapOrder = get(hazardsMapOrderState);
    return getHazardSelectionAggregate({ get }, hazardsMapOrder);
  }
});
