import { DataFilterExtension } from '@deck.gl/extensions';
import { createElement } from 'react';

import { VectorTarget } from '@nismod/irv-lib/data-map/types';
import { ViewLayer } from '@nismod/irv-lib/data-map/view-layers';
import { selectableMvtLayer } from '@nismod/irv-lib/deck/layers/selectable-mvt-layer';
import { dataColorMap } from '@nismod/irv-lib/deck/props/color-map';
import { fillColor } from '@nismod/irv-lib/deck/props/style';
import { VectorLegend } from '@nismod/irv-lib/map/legend/VectorLegend';

import { SolutionHoverDescription } from './MarineHoverDescription';
import { getFeatureId } from '@nismod/irv-lib/deck/utils/get-feature-id';

function filterRange(value: boolean) {
  return value ? [1, 1] : [0, 1];
}

export function marineViewLayer({ dataFn, colorFn, filters }): ViewLayer {
  return {
    id: 'marine',
    group: null,
    interactionGroup: 'solutions',
    fn: ({ deckProps, selection }) => {
      const target = selection?.target as VectorTarget;
      const selectedFeatureIds = [getFeatureId(target?.feature)];
      return selectableMvtLayer(
        {
          selectionOptions: {
            selectedFeatureIds,
            polygonOffset: -3000,
          },
        },
        deckProps,
        {
          data: '/api/tiles/vector/data/natural_marine_combined.json',
          binary: false,
          filled: true,
          stroked: true,

          getLineColor: [250, 250, 250],
          getLineWidth: 2,
          lineWidthUnit: 'meters',
        },
        {
          getFilterValue: ({ properties }) => [
            parseInt(properties.within_coral_500m ?? '0'),
            parseInt(properties.within_seagrass_500m ?? '0'),
            parseInt(properties.within_mangrove_500m ?? '0'),
          ],
          filterRange: [
            filterRange(filters.location_filters.within_coral_500m),
            filterRange(filters.location_filters.within_seagrass_500m),
            filterRange(filters.location_filters.within_mangrove_500m),
          ],

          extensions: [new DataFilterExtension({ filterSize: 3 })],
        },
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
      return createElement(SolutionHoverDescription, { key: this.id, target, viewLayer: this });
    },
  };
}
