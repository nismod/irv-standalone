import { createElement } from 'react';

import { ASSETS_SOURCE } from '@nismod/irv-lib/data-map/layers/assets/source';
import { colorMap } from '@nismod/irv-lib/color-map';
import { ViewLayer } from '@nismod/irv-lib/data-map/view-layers';
import { VectorTarget } from '@nismod/irv-lib/data-map/types';
import { selectableMvtLayer } from '@nismod/irv-lib/deck/layers/selectable-mvt-layer';
import { border, fillColor, pointRadius } from '@nismod/irv-lib/deck/props/style';
import { dataColorMap } from '@nismod/irv-lib/deck/props/color-map';
import { VectorLegend } from '@nismod/irv-lib/map/legend/VectorLegend';

import { getDroughtDataAccessor } from './data-access';
import { getDroughtOptionsDataFormats } from './data-formats';
import { DroughtOptionsHoverDescription } from './DroughtOptionsHoverDescription';
import { getFeatureId } from '@nismod/irv-lib/deck/utils/get-feature-id';

export function droughtOptionsViewLayer({ fieldSpec, colorSpec }): ViewLayer {
  const dataFn = getDroughtDataAccessor(fieldSpec);
  const colorFn = colorMap(colorSpec);
  return {
    id: 'drought_options',
    group: null,
    interactionGroup: 'drought',
    dataAccessFn: getDroughtDataAccessor,
    dataFormatsFn: getDroughtOptionsDataFormats,
    styleParams: {
      colorMap: {
        fieldSpec,
        colorSpec,
      },
    },
    fn: ({ deckProps, selection, zoom }) => {
      const target = selection?.target as VectorTarget;
      const selectedFeatureIds = [getFeatureId(target?.feature)];
      return selectableMvtLayer(
        {
          selectionOptions: {
            selectedFeatureIds,
          },
        },
        deckProps,
        {
          data: ASSETS_SOURCE.getDataUrl({ assetId: 'drought_options' }),

          filled: true,
        },
        pointRadius(zoom),
        border([255, 255, 255]),
        fillColor(dataColorMap(dataFn, colorFn)),
      );
    },
    renderLegend() {
      const { colorMap } = this.styleParams;
      const key = `${colorMap.fieldSpec.fieldGroup}-${colorMap.fieldSpec.field}`;
      const legendFormatConfig = this.dataFormatsFn(colorMap.fieldSpec);
      return createElement(VectorLegend, { key, colorMap, legendFormatConfig });
    },
    renderTooltip({ target }: { target: VectorTarget }) {
      return createElement(DroughtOptionsHoverDescription, {
        key: this.id,
        target,
        viewLayer: this,
      });
    },
  };
}
