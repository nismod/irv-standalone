import { MVTLayer, TileLayer, BitmapLayer, GeoJsonLayer } from 'deck.gl';
import { ConfigTree } from '../../nested-config/config-tree';
import { flattenConfig } from '../../nested-config/flatten-config';
import { mergeObjects, mergeValue } from '../../nested-config/merge-objects';

const deckPropsMergeStrategies = {
  updateTriggers: mergeValue,
  loadOptions: mergeValue,
};

/**
 * A function to merge multiple props objects passed to a Deck.GL layer.
 * This extends the base Deck.GL behaviour in a few ways:
 * - falsy elements of the array are ignored
 * - nested arrays are flattened
 * - compound props (currently only `updateTriggers`) are merged instead of overwritten
 */
function mergeDeckProps(...props: ConfigTree<object>): object {
  const flattenedProps = flattenConfig(props);

  return mergeObjects(flattenedProps, deckPropsMergeStrategies);
}

function wrap(deckClass) {
  return (...props) => new deckClass(mergeDeckProps(props));
}

const wrappedMvtLayer = wrap(MVTLayer);
export function mvtLayer(...props) {
  return wrappedMvtLayer(
    {
      loadOptions: {
        fetch: {
          credentials: 'include',
        },
      },
    },
    props,
  );
}
export const tileLayer = wrap(TileLayer);
export const bitmapLayer = wrap(BitmapLayer);
export const geoJsonLayer = wrap(GeoJsonLayer);
