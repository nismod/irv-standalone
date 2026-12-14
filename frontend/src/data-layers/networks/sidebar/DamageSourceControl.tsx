import {
  FormControl,
  FormControlLabel,
  RadioGroup,
  FormLabel,
  MenuItem,
  Radio,
  Select,
  FormHelperText,
} from '@mui/material';
import { useId } from 'react';
import { useAtom, useAtomValue, useSetAtom } from 'jotai';

import { StateEffectRoot } from '@nismod/irv-lib/recoil/state-effects/StateEffectRoot';
import { InputSection } from '@nismod/irv-lib/sidebar/ui/InputSection';
import { damageSourceState, damageTypeState } from '@nismod/irv-lib/state/damage-map';
import { damageQuantileState, damageScenarioState } from '../state/damage-scenarios';
import { ParamDropdown } from '@nismod/irv-lib/controls/ParamDropdown';
import { type DamageQuantile, damageQuantileOptions } from 'data-layers/assets/damage-quantiles';
import { modelParametersState } from '@nismod/irv-lib/model-scenarios/state';
import { ModelParameterControls } from '@nismod/irv-lib/model-scenarios/ModelParameterControls';
import {
  ModelParameterControl,
  type NumericControl,
} from '@nismod/irv-lib/model-scenarios/ModelParameterControl';
import {
  damageScenarioSyncState,
  damageSourceStateEffect,
  damageRasterReturnPeriodState,
} from 'app/state/damage-mapping/damage-map';
import { LayerStylePanel } from '@nismod/irv-lib/sidebar/ui/LayerStylePanel';

import { hazardsMetadataState } from 'data-layers/hazards/state/metadata';

export const DamageSourceControl = ({
  numericControl = 'select',
}: {
  numericControl?: NumericControl;
}) => {
  const HAZARDS_METADATA = useAtomValue(hazardsMetadataState);
  const { catalog, hazards, selectedHazard, rows, result } = useAtomValue(damageScenarioState);
  const setDamageSource = useSetAtom(damageSourceState);
  const setParameters = useSetAtom(modelParametersState('damages_expected'));
  const [damageType, setDamageType] = useAtom(damageTypeState);
  const [damageQuantile, setDamageQuantile] = useAtom(damageQuantileState);
  const id = useId();
  const returnPeriod = useAtomValue(damageRasterReturnPeriodState);

  return (
    <>
      <StateEffectRoot state={damageScenarioSyncState} effect={damageSourceStateEffect} />
      <LayerStylePanel>
        <InputSection>
          <FormControl fullWidth>
            <FormLabel id={`${id}-damage-type`}>Damage type</FormLabel>
            <Select<string>
              labelId={`${id}-damage-type`}
              variant="standard"
              value={damageType}
              onChange={(e) => setDamageType(e.target.value)}
            >
              <MenuItem value="direct">Direct Damages</MenuItem>
              <MenuItem value="indirect">Economic Losses</MenuItem>
            </Select>
          </FormControl>
        </InputSection>
        <InputSection>
          <FormControl component="fieldset" fullWidth>
            <FormLabel component="legend" id={`${id}-hazard`}>
              Hazard
            </FormLabel>
            <RadioGroup
              aria-labelledby={`${id}-hazard`}
              name={`${id}-hazard`}
              value={selectedHazard ?? ''}
              onChange={(_event, value) => setDamageSource(value)}
            >
              {hazards.map((hazard) => (
                <FormControlLabel
                  key={hazard}
                  label={HAZARDS_METADATA[hazard]?.label ?? hazard}
                  value={hazard}
                  control={<Radio />}
                />
              ))}
            </RadioGroup>
          </FormControl>
        </InputSection>
        {damageType === 'direct' && result && (
          <InputSection>
            <ParamDropdown<DamageQuantile>
              title="Damage percentile"
              value={damageQuantile}
              options={damageQuantileOptions}
              onChange={setDamageQuantile}
            />
          </InputSection>
        )}
        <InputSection>
          <ModelParameterControls
            rows={catalog ? rows : undefined}
            parameters={result?.parameters ?? null}
            onChange={setParameters}
            numericControl={numericControl}
            error={catalog?.error}
            emptyMessage={hazards.length ? 'Choose a hazard to view damage results.' : undefined}
          />
          {returnPeriod && (
            <>
              <ModelParameterControl
                title="Return period (years)"
                value={returnPeriod.value}
                options={returnPeriod.options}
                onChange={() => undefined}
                numericControl={numericControl}
                disabled
              />
              <FormHelperText>
                Fixed to the maximum available for the matching hazard map. Damage values are
                expected annual estimates.
              </FormHelperText>
            </>
          )}
        </InputSection>
      </LayerStylePanel>
    </>
  );
};
