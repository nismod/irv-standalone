import { useAtomValue } from 'jotai';
import { mapViewConfig } from '@nismod/irv-lib/state/map-view/map-view-config';
import { Table, TableBody, TableCell, TableContainer, TableHead, TableRow } from '@mui/material';

import { getCurrencySymbol, numFormat, unique } from '@nismod/irv-lib/helpers';

const padding = { px: 0.25, py: 0.25 };

export const AdaptationTable = ({ options }) => {
  const currency = useAtomValue(mapViewConfig).app.currency;
  const currencySymbol = getCurrencySymbol(currency);
  const parameterNames: string[] = unique<string>(
    options.flatMap((option) => Object.keys(option.parameters)),
  );
  return (
    <TableContainer sx={{ maxHeight: 260 }} tabIndex={0}>
      <Table size="small" padding="none" stickyHeader>
        <TableHead>
          <TableRow>
            <TableCell sx={padding}>Hazard</TableCell>
            {parameterNames.map((name) => (
              <TableCell sx={padding} key={name}>
                {name}
              </TableCell>
            ))}
            <TableCell sx={padding}>Protection Standard</TableCell>
            <TableCell sx={padding} align="right">
              <abbr title="Benefit Cost Ratio">BCR</abbr>
            </TableCell>
            <TableCell sx={padding} align="right">
              Cost
            </TableCell>
            <TableCell sx={{ pr: 0, pl: padding.px, py: padding.py }} align="right">
              Avoided Risk ({currencySymbol})
            </TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {options.map((d) => (
            <TableRow
              key={`${d.hazard}-${JSON.stringify(d.parameters)}-${d.adaptation_protection_level}`}
            >
              <TableCell sx={{ pl: 0, pr: padding.px, py: padding.py }}>{d.hazard}</TableCell>
              {parameterNames.map((name) => (
                <TableCell sx={padding} key={name}>
                  {String(d.parameters[name] ?? '')}
                </TableCell>
              ))}
              <TableCell sx={padding}>{d.adaptation_protection_level}</TableCell>
              <TableCell sx={padding} align="right">
                {numFormat((d.benefit_npv ?? 0) / (d.cost_npv ?? 1))}
              </TableCell>
              <TableCell sx={padding} align="right">
                {numFormat(d.cost_npv)}
              </TableCell>
              <TableCell sx={{ pr: 0, pl: padding.px, py: padding.py }} align="right">
                {numFormat(d.benefit_npv)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
};
