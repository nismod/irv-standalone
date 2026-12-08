import { createElement } from 'react';

import { rasterTileLayer } from '@nismod/irv-lib/deck/layers/raster-tile-layer';
import { ViewLayer } from '@nismod/irv-lib/data-map/view-layers';
import { RasterTarget } from '@nismod/irv-lib/data-map/types';
import { type RasterLayer } from '@nismod/irv-lib/api-client';

import { HazardLegend } from './HazardLegend';
import { HazardHoverDescription } from './HazardHoverDescription';
import { HAZARD_SOURCE, type HazardSourceMetadata } from './source';
import { getHazardColorSpec } from './state/metadata';
import { type HazardParams } from './state/data-selection';

export function getHazardId(hazardType: string, hazardParams: HazardParams) {
  const serialisedParams = Object.entries(hazardParams)
    .filter(([, value]) => value != null)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, value]) => `${key}_${value}`)
    .join('__');

  return [hazardType, serialisedParams].filter(Boolean).join('__');
}

export function hazardViewLayer(
  hazardType: string,
  hazardParams: HazardParams,
  sourceMetadata: HazardSourceMetadata,
  dataset?: RasterLayer,
): ViewLayer {
  const magFilter = ['cyclone', 'storm'].includes(hazardType) ? 'nearest' : 'linear';
  const deckId = getHazardId(hazardType, hazardParams);

  return {
    id: hazardType,
    stackingOrder: dataset?.stacking_order,
    group: 'hazards',
    spatialType: 'raster',
    interactionGroup: 'hazards',
    params: { hazardType, hazardParams },
    fn: ({ deckProps }) => {
      const { scheme, range } = getHazardColorSpec(dataset);
      const data = HAZARD_SOURCE.getDataUrl(
        { hazardType, hazardParams, sourceMetadata },
        { scheme, range },
      );
      if (!data) {
        return [];
      }

      return rasterTileLayer(
        {
          textureParameters: {
            magFilter,
          },
          opacity: ['storm', 'cyclone'].includes(hazardType) ? 0.6 : 1,
        },
        deckProps,
        {
          id: `${hazardType}@${deckId}`, // follow the convention viewLayerId@deckLayerId
          data,
          refinementStrategy: 'no-overlap',
        },
      );
    },
    renderLegend() {
      return createElement(HazardLegend, {
        key: hazardType,
        viewLayer: this,
      });
    },
    renderTooltip({ target }: { target: RasterTarget }) {
      return createElement(HazardHoverDescription, { key: this.id, target, viewLayer: this });
    },
  };
}
