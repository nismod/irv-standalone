import { FC } from 'react';
import { useAtom, useAtomValue, useSetAtom } from 'jotai';
import startCase from 'lodash/startCase';
import lowerCase from 'lodash/lowerCase';
import { FormLabel, Typography } from '@mui/material';
import { Box } from '@mui/system';

import { CustomNumberSlider } from '@nismod/irv-lib/controls/CustomSlider';
import { ParamDropdown } from '@nismod/irv-lib/controls/ParamDropdown';
import { StateEffectRoot } from '@nismod/irv-lib/recoil/state-effects/StateEffectRoot';

import { InputRow } from '@nismod/irv-lib/sidebar/ui/InputRow';
import { InputSection } from '@nismod/irv-lib/sidebar/ui/InputSection';
import { LayerStylePanel } from '@nismod/irv-lib/sidebar/ui/LayerStylePanel';
import { DataParam } from '@nismod/irv-lib/sidebar/ui/params/DataParam';
import { dataParamState } from '@nismod/irv-lib/state/data-params';
import { modelParametersState } from '@nismod/irv-lib/model-scenarios/state';
import { ModelParameterControls } from '@nismod/irv-lib/model-scenarios/ModelParameterControls';

import {
  adaptationDataParamsStateEffect,
  adaptationFieldState,
  adaptationLayerSpecState,
  adaptationScenarioState,
} from '../state/layer';

function hazardLabel(val) {
  switch (val) {
    case 'flooding':
      return 'Flooding';
    case 'TC':
      return 'Cyclones';
    default:
      return autoLabel(val);
  }
}

function autoLabel(x) {
  return startCase(lowerCase(x));
}

function makeOptions(values, labelFn = (x) => x) {
  return values.map((val) => ({
    value: val,
    label: labelFn(val),
  }));
}
export const AdaptationControl: FC = () => {
  const [adaptationField, setAdaptationField] = useAtom(adaptationFieldState);
  const { catalog, hazards, hazard, rows, names, optionRows, result } =
    useAtomValue(adaptationScenarioState);
  const setParameters = useSetAtom(modelParametersState('adaptation'));
  const setHazard = useSetAtom(dataParamState({ group: 'adaptation', param: 'hazard' }));
  const setName = useSetAtom(dataParamState({ group: 'adaptation', param: 'adaptation_name' }));
  const setLevel = useSetAtom(
    dataParamState({ group: 'adaptation', param: 'adaptation_protection_level' }),
  );
  const levels = optionRows.map((row) => row.adaptation_protection_level);
  return (
    <LayerStylePanel>
      <StateEffectRoot state={adaptationLayerSpecState} effect={adaptationDataParamsStateEffect} />
      <InputSection>
        <InputRow>
          <DataParam group="adaptation" id="sector">
            {({ value, onChange, options }) => (
              <ParamDropdown
                title="Sector"
                value={value}
                onChange={onChange}
                options={makeOptions(options, autoLabel)}
              />
            )}
          </DataParam>
          <DataParam group="adaptation" id="subsector">
            {({ value, onChange, options }) => (
              <ParamDropdown
                title="Sub-sector"
                value={value}
                onChange={onChange}
                options={makeOptions(options, autoLabel)}
              />
            )}
          </DataParam>
        </InputRow>
      </InputSection>
      <InputSection>
        <DataParam group="adaptation" id="asset_type">
          {({ value, onChange, options }) => (
            <ParamDropdown
              title="Asset type"
              value={value}
              onChange={onChange}
              options={makeOptions(options, autoLabel)}
            />
          )}
        </DataParam>
      </InputSection>
      <InputSection>
        <FormLabel>Adaptation for</FormLabel>
        <InputRow>
          <ParamDropdown
            title="Hazard"
            value={hazard ?? ''}
            onChange={setHazard}
            options={makeOptions(hazards, hazardLabel)}
          />
        </InputRow>
        <ModelParameterControls
          rows={catalog ? rows : undefined}
          parameters={result?.parameters ?? null}
          onChange={setParameters}
          error={catalog?.error}
        />
      </InputSection>
      <InputSection>
        <ParamDropdown
          title="Adaptation type"
          value={result?.adaptation_name ?? ''}
          onChange={setName}
          options={names}
        />
      </InputSection>
      <InputSection>
        {levels.length > 2 ? (
          <>
            <FormLabel>Protection level</FormLabel>
            <CustomNumberSlider
              title="Protection level"
              value={result?.adaptation_protection_level}
              onChange={setLevel}
              marks={levels}
            />
          </>
        ) : (
          <ParamDropdown
            title="Protection level"
            value={result?.adaptation_protection_level ?? ''}
            onChange={setLevel}
            options={levels}
          />
        )}
      </InputSection>

      <InputSection>
        <ParamDropdown<typeof adaptationField>
          title="Displayed variable"
          value={adaptationField}
          onChange={setAdaptationField}
          options={[
            { value: 'avoided_ead_mean', label: 'Avoided Expected Annual Damages' },
            { value: 'adaptation_cost', label: 'Adaptation Cost' },
            { value: 'cost_benefit_ratio', label: 'Cost-Benefit Ratio' },
          ]}
        />
        {adaptationField === 'cost_benefit_ratio' ? (
          <Box mt={1}>
            <Typography>The cost-benefit ratio is calculated using the following formula:</Typography>
            <Typography>Avoided Direct Damages / Adaptation Cost</Typography>
          </Box>
        ) : null}
      </InputSection>
    </LayerStylePanel>
  );
};
