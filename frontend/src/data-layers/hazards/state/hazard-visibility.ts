import { atom } from 'jotai';

import { activeDamageHazardState, showDamagesState } from 'app/state/damage-mapping/damage-map';

import { hazardsMapOrderState, hazardsMetadataState } from './metadata';
import { getHazardSelectionAggregate } from './data-selection';

export const hazardVisibilityState = atom((get) => {
  if (get(showDamagesState)) {
    const hazard = get(activeDamageHazardState);
    const metadata = get(hazardsMetadataState);
    return getHazardSelectionAggregate(
      { get },
      hazard && metadata[hazard]?.has_access ? [hazard] : [],
    );
  } else {
    const hazardsMapOrder = get(hazardsMapOrderState);
    return getHazardSelectionAggregate({ get }, hazardsMapOrder);
  }
});
