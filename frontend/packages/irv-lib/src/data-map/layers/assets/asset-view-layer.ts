import { createElement } from 'react';

import {
  StyleParams,
  ViewLayer,
  ViewLayerDataAccessFunction,
  ViewLayerFunctionOptions,
} from '../../view-layers';
import { VectorTarget } from '../../types';
import { selectableMvtLayer } from '../../../deck/layers/selectable-mvt-layer';
import { VectorLegend } from '../../../map/legend/VectorLegend';
import { getFeatureId } from '../../../deck/utils/get-feature-id';

import { ASSETS_SOURCE } from './source';

interface ViewLayerMetadata {
  group: string;
  spatialType: string;
  interactionGroup: string;
}

export function assetViewLayer(
  assetId: string,
  metadata: ViewLayerMetadata,
  selectionPolygonOffset: number,
  customFn: ({ zoom, styleParams }: { zoom: number; styleParams?: StyleParams }) => object[],
  customDataAccessFn: ViewLayerDataAccessFunction,
): ViewLayer {
  const { group, spatialType, interactionGroup } = metadata;

  return {
    id: assetId,
    group,
    spatialType,
    interactionGroup,
    params: {
      assetId,
    },
    fn({ deckProps, zoom, selection, dataFetcher }: ViewLayerFunctionOptions) {
      const styleParams = this?.styleParams;
      const target = selection?.target as VectorTarget;
      const selectedFeatureId = getFeatureId(target?.feature);
      const selectedFeatureIds = selectedFeatureId == null ? null : [selectedFeatureId];
      const dataLoader = customDataAccessFn?.(styleParams?.colorMap?.fieldSpec)?.dataLoader;
      return selectableMvtLayer(
        {
          selectionOptions: {
            selectedFeatureIds,
            polygonOffset: selectionPolygonOffset,
          },
          dataLoaderOptions: {
            dataLoader,
            dataFetcher,
          },
        },
        deckProps,
        {
          data: ASSETS_SOURCE.getDataUrl({ assetId }),
        },
        ...customFn({ zoom, styleParams }),
      );
    },
    dataAccessFn: customDataAccessFn,
    dataFormatsFn: null,
    renderLegend() {
      const { colorMap } = this.styleParams;
      const key = `${colorMap.fieldSpec.fieldGroup}-${colorMap.fieldSpec.field}`;
      const legendFormatConfig = this.dataFormatsFn(colorMap.fieldSpec);
      return createElement(VectorLegend, { key, colorMap, legendFormatConfig });
    },
  };
}
