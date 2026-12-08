import { atom } from 'jotai';

import { ViewLayer } from '@nismod/irv-lib/data-map/view-layers';
import { dataParamState } from '@nismod/irv-lib/state/data-params';

import { sectionVisibilityState, sectionStyleValueState } from '@nismod/irv-lib/state/sections';

import { type RiskParams } from 'app/config/sidebar/RISK_DOMAINS';
import { riskViewLayer } from '../risk-view-layer';
import { risksMetadataState } from './metadata';
import * as RISKS_COLOR_MAPS from '../color-maps';

export const risksLayerState = atom<ViewLayer[]>((get) => {
  const riskVisibility = get(sectionVisibilityState('risks'));
  if (!riskVisibility) {
    return [];
  }

  const riskType = get(sectionStyleValueState('risks'));
  const risksMetadata = get(risksMetadataState);
  if (!risksMetadata[riskType] || !RISKS_COLOR_MAPS[riskType]) {
    return [];
  }

  const sectorParam = get(dataParamState({ group: 'risks', param: 'sector' }));
  const returnPeriodParam = get(dataParamState({ group: 'risks', param: 'returnPeriod' }));
  const epochParam = get(dataParamState({ group: 'risks', param: 'epoch' }));
  const rcpParam = get(dataParamState({ group: 'risks', param: 'rcp' }));
  const confidenceParam = get(dataParamState({ group: 'risks', param: 'confidence' }));

  if (
    [sectorParam, returnPeriodParam, epochParam, rcpParam, confidenceParam].some(
      (param) => param === null,
    )
  ) {
    return [];
  }

  const dataParams: RiskParams = {
    sector: String(sectorParam),
    returnPeriod: Number(returnPeriodParam),
    epoch: Number(epochParam),
    rcp: String(rcpParam),
    confidence: confidenceParam,
  };
  return [riskViewLayer(riskType, dataParams, risksMetadata)];
});
