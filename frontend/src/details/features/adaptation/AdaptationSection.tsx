import { Box } from '@mui/system';
import { IconButton, Typography } from '@mui/material';

import { AdaptationResult } from '@nismod/irv-lib/api-client';
import { AdaptationTable } from './AdaptationTable';
import Download from '@mui/icons-material/Download';
import { downloadFile, unique } from '@nismod/irv-lib/helpers';
import { Fragment, useMemo } from 'react';

type AdaptationOption = Omit<AdaptationResult, 'parameters'> & {
  parameters: Record<string, unknown>;
};

function makeAdaptationCsv(options: AdaptationOption[]) {
  const parameterNames = unique(options.flatMap((option) => Object.keys(option.parameters)));
  const header =
    [
      'adaptation_name',
      'hazard',
      ...parameterNames,
      'adaptation_protection_level',
      'cost_npv',
      'benefit_npv',
    ].join(',') + '\n';

  return (
    header +
    options
      .map((d) =>
        [
          `"${d.adaptation_name}"`,
          d.hazard,
          ...parameterNames.map((name) => d.parameters[name]),
          d.adaptation_protection_level,
          d.cost_npv,
          d.benefit_npv,
        ].join(','),
      )
      .join('\n')
  );
}

export const AdaptationSection = ({ fd }) => {
  const options: AdaptationOption[] = useMemo(() => {
    return (fd?.adaptation.map((d: AdaptationResult) => ({
      ...d,
      parameters: d.parameters as Record<string, unknown>,
    })) ?? []);
  }, [fd]);
  const option_names = useMemo(
    () => unique(options.map((d) => d.adaptation_name)),
    [options],
  ).sort();

  return (
    <>
      <Box py={2}>
        <Box position="relative">
          <Typography variant="h6" component="h2">
            Adaptation Options
          </Typography>
          <IconButton
            sx={{
              position: 'absolute',
              top: 0,
              right: 0,
            }}
            title="Download CSV with adaptation options data"
            onClick={() =>
              downloadFile(
                makeAdaptationCsv(options),
                'text/csv',
                `feature_${fd.id}_adaptation.csv`,
              )
            }
          >
            <Download />
          </IconButton>
        </Box>
        <Box>
          {options.length ? (
            option_names.map((name) => {
              const filteredOptions = options.filter((o) => o.adaptation_name === name);
              return (
                <Fragment key={name}>
                  <Typography variant="subtitle2" component="h3" sx={{ mt: 2, mb: 1 }}>
                    {name}
                  </Typography>
                  <Typography variant="body2" component="p" sx={{ mb: 2 }}>
                    The adaptation costs and benefits, subject to different climate scenarios and
                    (for some options) protection standards, assuming a 15-day disruption.
                  </Typography>

                  <AdaptationTable options={filteredOptions} />
                </Fragment>
              );
            })
          ) : (
            <Typography variant="body2" color="textSecondary">
              No adaptation options evaluated.
            </Typography>
          )}
        </Box>
      </Box>
    </>
  );
};
