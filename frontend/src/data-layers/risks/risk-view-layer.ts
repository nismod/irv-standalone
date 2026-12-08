import { createElement } from 'react';
import { type RiskParams } from 'app/config/sidebar/RISK_DOMAINS';

import { rasterTileLayer } from '@nismod/irv-lib/deck/layers/raster-tile-layer';
import { ViewLayer } from '@nismod/irv-lib/data-map/view-layers';
import { RasterTarget } from '@nismod/irv-lib/data-map/types';

import { RiskLegend } from './RiskLegend';
import { RiskHoverDescription } from './RiskHoverDescription';
import * as RISKS_COLOR_MAPS from './color-maps';
import { type RisksMetadata } from './state/metadata';
import { RISK_SOURCE } from './source';

export function getRiskId<
  F extends string, // risk variable
  RP extends number,
  RCP extends string,
  E extends number,
  C extends number | string,
>({
  riskType,
  sector,
  returnPeriod,
  rcp,
  epoch,
  confidence,
}: {
  riskType: F;
  sector: string;
  returnPeriod: RP;
  rcp: RCP;
  epoch: E;
  confidence: C;
}) {
  return `${riskType}__${sector}__rp_${returnPeriod}__rcp_${rcp}__epoch_${epoch}__conf_${confidence}` as const;
}

export function riskViewLayer(
  riskType: string,
  riskParams: RiskParams,
  risksMetadata: RisksMetadata,
): ViewLayer {
  const { sector, returnPeriod, rcp, epoch, confidence } = riskParams;

  const deckId = getRiskId({ riskType, sector, returnPeriod, rcp, epoch, confidence });

  return {
    id: riskType,
    group: 'risks',
    spatialType: 'raster',
    interactionGroup: 'risks',
    params: { riskType, riskParams },
    fn: ({ deckProps }) => {
      const { scheme, range } = RISKS_COLOR_MAPS[riskType];
      const dataURL = RISK_SOURCE.getDataUrl(
        {
          riskType,
          sector,
        },
        { scheme, range },
      );

      // Set layer opacity
      let opacity: number;
      if (riskType in risksMetadata) {
        // Reduced opacity for hotspot raster layers
        opacity = 0.4;
      } else if (riskType === 'cyclone') {
        opacity = 0.6;
      } else {
        opacity = 1;
      }

      return rasterTileLayer(
        {
          textureParameters: { magFilter: 'linear' },
          opacity: opacity,
        },
        deckProps,
        {
          id: `${riskType}@${deckId}`, // follow the convention viewLayerId@deckLayerId
          data: dataURL,
          refinementStrategy: 'no-overlap',
        },
      );
    },
    renderLegend() {
      return createElement(RiskLegend, {
        key: riskType,
        viewLayer: this,
      });
    },
    renderTooltip({ target }: { target: RasterTarget }) {
      return createElement(RiskHoverDescription, { key: this.id, target, viewLayer: this });
    },
  };
}
