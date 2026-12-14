import { useState } from 'react';
import { Box, Stack, TableCell, Typography } from '@mui/material';
import { useAtom, useAtomValue } from 'jotai';

import { mapViewConfig } from '@nismod/irv-lib/state/map-view/map-view-config';
import { FieldSpec } from '@nismod/irv-lib/data-map/view-layers';

import { FieldSpecControl } from '@nismod/irv-lib/asset-list/FieldSpecControl';
import { ParamDropdown } from '@nismod/irv-lib/controls/ParamDropdown';
import { SortedAssetTable } from '@nismod/irv-lib/asset-list/SortedAssetTable';
import { LayerSpec, ListFeature } from '@nismod/irv-lib/asset-list/use-sorted-features';
import { ExpandableRow } from '@nismod/irv-lib/asset-list/ExpandableRow';
import { FeatureSidebarContent } from 'details/features/FeatureSidebarContent';
import { getAssetDataFormats } from 'data-layers/assets/data-formats';
import {
  type DamageQuantile,
  damageQuantileOptions,
  defaultDamageQuantile,
} from 'data-layers/assets/damage-quantiles';
import { hazardsMetadataState } from 'data-layers/hazards/state/metadata';
import {
  modelParametersState,
  scenarioCatalogState,
  scenarioQueryKey,
} from '@nismod/irv-lib/model-scenarios/state';
import {
  ModelScenario,
  ModelType,
  scenarioDimensions,
  scenariosForHazard,
  selectResult,
} from '@nismod/irv-lib/model-scenarios/scenarios';

export const AssetListPage = () => {
  const hazardsMetadata = useAtomValue(hazardsMetadataState);
  const [layerSpec] = useState<LayerSpec>({
    sector: 'power',
    subsector: 'transmission',
    asset_type: 'High Voltage',
  });

  const [model, setModel] = useState<ModelType>('damages_expected');
  const [requestedHazard, setHazard] = useState<string | null>(null);
  const [damageQuantile, setDamageQuantile] = useState<DamageQuantile>(defaultDamageQuantile);
  const [dimensions, setDimensions] = useState<Partial<ModelScenario>>({});
  const [parameters, setParameters] = useAtom(modelParametersState(model));
  const catalog = useAtomValue(scenarioCatalogState(scenarioQueryKey(model, layerSpec)));
  const hazards = [...new Set(catalog?.rows.map((row) => row.hazard) ?? [])];
  const hazard = hazards.find((option) => option === requestedHazard) ?? hazards[0] ?? null;
  const rows = scenariosForHazard(catalog?.rows ?? [], hazard);
  const result = selectResult(rows, parameters, model === 'adaptation' ? dimensions : {});
  const selectedFieldSpec: FieldSpec | null = result
    ? {
        fieldGroup: model,
        fieldDimensions: scenarioDimensions(result),
        field: model === 'damages_expected' ? damageQuantile : 'avoided_ead_mean',
        fieldParams: {},
      }
    : null;

  const currency = useAtomValue(mapViewConfig).app.currency;
  const fieldSpec: FieldSpec | null = selectedFieldSpec
    ? {
        ...selectedFieldSpec,
        unit:
          selectedFieldSpec.field === 'cost_benefit_ratio'
            ? undefined
            : `${currency}${['eael_mean', 'avoided_eael_mean'].includes(selectedFieldSpec.field) ? '/day' : ''}`,
      }
    : null;

  const [selectedFeature, setSelectedFeature] = useState<ListFeature>(null);

  const formats = fieldSpec ? getAssetDataFormats(fieldSpec, hazardsMetadata) : null;

  return (
    <>
      <article>
        <Stack spacing={2}>
          <Typography variant="h4">Asset list</Typography>
          <Box>
            <Typography variant="h6">Choose variable to sort assets by</Typography>

            <FieldSpecControl
              model={model}
              onModelChange={setModel}
              hazards={hazards}
              hazard={hazard}
              onHazardChange={setHazard}
              rows={catalog ? rows : undefined}
              result={result}
              onParametersChange={setParameters}
              error={catalog?.error}
              onDimensionChange={(next) => setDimensions((previous) => ({ ...previous, ...next }))}
            />
            {model === 'damages_expected' && result && (
              <ParamDropdown<DamageQuantile>
                title="Damage percentile"
                value={damageQuantile}
                options={damageQuantileOptions}
                onChange={setDamageQuantile}
              />
            )}
          </Box>
          {fieldSpec && (
            <SortedAssetTable
              layerSpec={layerSpec}
              fieldSpec={fieldSpec}
              header={
                <>
                  <TableCell>#</TableCell>
                  <TableCell>Asset ID</TableCell>
                  <TableCell>{formats.getDataLabel(fieldSpec)}</TableCell>
                </>
              }
              renderRow={(feature, localIndex, globalIndex) => (
                <ExpandableRow
                  key={feature.string_id}
                  expanded={selectedFeature === feature}
                  onExpandedChange={(newExpanded) =>
                    setSelectedFeature(newExpanded ? feature : null)
                  }
                  expandableContent={
                    <>
                      <FeatureSidebarContent
                        feature={{ id: feature.id }}
                        assetType={feature.layer}
                      />
                    </>
                  }
                >
                  <TableCell>{globalIndex + 1}</TableCell>
                  <TableCell>{feature.string_id}</TableCell>
                  <TableCell>{formats.getValueFormatted(feature.value, fieldSpec)}</TableCell>
                </ExpandableRow>
              )}
            />
          )}
        </Stack>
      </article>
    </>
  );
};
