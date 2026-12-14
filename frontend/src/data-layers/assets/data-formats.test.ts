import { describe, expect, it } from 'vitest';
import { getAssetDataFormats } from './data-formats';

describe('damage labels', () => {
  it('labels the selected direct-damage percentile and hazard', () => {
    const fieldSpec = {
      fieldGroup: 'damages_expected',
      field: 'damage_q95',
      fieldDimensions: { hazard: 'fluvial', parameters: { GWL: 2 } },
    };
    const formats = getAssetDataFormats(fieldSpec, { fluvial: { label: 'River flooding' } });
    expect(formats.getDataLabel(fieldSpec)).toBe('Direct Damages (River flooding, P95)');
  });
});
