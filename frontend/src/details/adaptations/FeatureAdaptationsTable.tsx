import ZoomIn from '@mui/icons-material/ZoomIn';
import ZoomOut from '@mui/icons-material/ZoomOut';
import { IconButton, TableCell, Typography } from '@mui/material';
import { Box } from '@mui/system';
import { ExpandableRow } from '@nismod/irv-lib/asset-list/ExpandableRow';
import { SortedAssetTable } from '@nismod/irv-lib/asset-list/SortedAssetTable';
import type { LayerSpec, ListFeature } from '@nismod/irv-lib/asset-list/use-sorted-features';
import { getAssetDataFormats } from 'data-layers/assets/data-formats';
import { FeatureSidebarContent } from 'details/features/FeatureSidebarContent';
import { BoundingBox, extendBbox } from '@nismod/irv-lib/bounding-box';
import { colorMap } from '@nismod/irv-lib/color-map';
import type { FieldSpec } from '@nismod/irv-lib/data-map/view-layers';
import { mapFitBoundsState } from '@nismod/irv-lib/map/MapBoundsFitter';
import { ColorBox } from '@nismod/irv-lib/map/tooltip/content/ColorBox';
import { useCallback, useMemo } from 'react';
import { atom, useAtom, useAtomValue, useSetAtom } from 'jotai';
import {
  adaptationColorSpecState,
  adaptationFieldSpecState,
  adaptationLayerSpecState,
} from 'data-layers/networks/state/layer';
import { hazardsMetadataState } from 'data-layers/hazards/state/metadata';

import './asset-table.css';

export const hoveredAdaptationFeatureState = atom(null as ListFeature);

export const selectedAdaptationFeatureState = atom(null as ListFeature);

const JAMAICA_BBOX: BoundingBox = [-79.61792, 16.788765, -74.575195, 19.487308];

export const FeatureAdaptationsTable = () => {
  const layerSpec = useAtomValue(adaptationLayerSpecState);
  const fieldSpec = useAtomValue(adaptationFieldSpecState);
  if (!fieldSpec) return <Typography>No adaptation scenario selected.</Typography>;

  return <RankedAdaptationAssets layerSpec={layerSpec} fieldSpec={fieldSpec} />;
};

export const RankedAdaptationAssets = ({
  layerSpec,
  fieldSpec,
}: {
  layerSpec: LayerSpec;
  fieldSpec: FieldSpec;
}) => {
  const colorSpec = useAtomValue(adaptationColorSpecState);
  const hazardsMetadata = useAtomValue(hazardsMetadataState);

  const setHoveredFeature = useSetAtom(hoveredAdaptationFeatureState);
  const [selectedFeature, setSelectedFeature] = useAtom(selectedAdaptationFeatureState);
  const setMapFitBounds = useSetAtom(mapFitBoundsState);

  const handleZoomInFeature = useCallback(
    (feature: ListFeature) => feature && setMapFitBounds(extendBbox(feature.bbox, 1)),
    [setMapFitBounds],
  );

  const handleZoomOutJamaica = useCallback(
    () => setMapFitBounds([...JAMAICA_BBOX]),
    [setMapFitBounds],
  );

  const colorFn = useMemo(() => colorMap(colorSpec), [colorSpec]);
  const { getDataLabel, getValueFormatted } = getAssetDataFormats(fieldSpec, hazardsMetadata);

  return (
    <>
      <Box position="absolute" top={0} right={25} zIndex={1000}>
        <IconButton onClick={handleZoomOutJamaica} title="Zoom out to whole island">
          <ZoomOut />
        </IconButton>
      </Box>
      <SortedAssetTable
        layerSpec={layerSpec}
        fieldSpec={fieldSpec}
        header={
          <>
            <TableCell width={10}>#</TableCell>
            <TableCell colSpan={2}>{getDataLabel(fieldSpec)}</TableCell>
          </>
        }
        renderRow={(feature, localIndex, globalIndex) => (
          <ExpandableRow
            key={feature.string_id}
            expanded={feature === selectedFeature}
            onExpandedChange={(expanded) => setSelectedFeature(expanded ? feature : null)}
            onMouseEnter={() => setHoveredFeature(feature)}
            onMouseLeave={() => setHoveredFeature(null)}
            expandableContent={
              <Box py={1}>
                <FeatureSidebarContent
                  feature={{ id: feature.id }}
                  assetType={feature.layer}
                  showRiskSection={false}
                />
              </Box>
            }
          >
            <TableCell>{globalIndex + 1}</TableCell>
            <TableCell>
              <ColorBox color={colorFn(feature.value)} />
              {getValueFormatted(feature.value, fieldSpec)}
            </TableCell>
            <TableCell>
              <IconButton
                title="Zoom in to asset"
                className="row-hovered-visible"
                size="small"
                sx={{
                  padding: 0,
                }}
                onClick={(e) => {
                  handleZoomInFeature(feature);
                  e.stopPropagation();
                }}
              >
                <ZoomIn />
              </IconButton>
            </TableCell>
          </ExpandableRow>
        )}
      />
    </>
  );
};
