import { atom } from 'jotai';
import bboxPolygon from '@turf/bbox-polygon';

import { ViewLayer, viewOnlyLayer } from '@nismod/irv-lib/data-map/view-layers';
import { hoveredAdaptationFeatureState } from 'details/adaptations/FeatureAdaptationsTable';
import { extendBbox } from '@nismod/irv-lib/bounding-box';
import { boundingBoxLayer } from '@nismod/irv-lib/deck/layers/bounding-box-layer';

export const featureBoundingBoxLayerState = atom<ViewLayer>((get) => {
  const hoveredAdaptationFeature = get(hoveredAdaptationFeatureState);

  if (!hoveredAdaptationFeature) return null;

  const geom = bboxPolygon(extendBbox(hoveredAdaptationFeature.bbox, 5));

  return viewOnlyLayer(`feature-bounding-box-${hoveredAdaptationFeature.id}`, ({ deckProps }) =>
    boundingBoxLayer({ bboxGeom: geom }, deckProps),
  );
});
