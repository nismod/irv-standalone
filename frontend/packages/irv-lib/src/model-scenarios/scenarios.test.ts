import { describe, expect, it } from 'vitest';
import type { FieldSpec } from '../data-map/view-layers';
import {
  changeParameter,
  ModelScenario,
  parameterKey,
  parameterOptions,
  scenarioDimensions,
  scenariosForHazard,
  selectParameters,
  selectResult,
  valueKey,
} from './scenarios';

const rows: ModelScenario[] = [
  { hazard: 'flood', parameters: { gwl: 1.5, slr: 0, member: 'a' } },
  { hazard: 'flood', parameters: { gwl: 2, slr: 0.5, member: 'a' } },
  { hazard: 'flood', parameters: { gwl: 2, slr: 1, member: 'b' } },
];

describe('model scenarios', () => {
  it('accepts JSON arrays, booleans and nested objects in FieldSpec model parameters', () => {
    const parameters = { enabled: true, members: [1, '1', false], settings: { optional: null } };
    const fieldSpec: FieldSpec = {
      fieldGroup: 'damages_expected',
      field: 'damage_q50',
      fieldDimensions: scenarioDimensions({ hazard: 'flood', parameters }),
    };
    expect(fieldSpec.fieldDimensions.parameters).toEqual(parameters);
  });

  it('keeps complete scenarios and their JSON types when changing sparse dimensions', () => {
    const selected = rows[0].parameters;
    expect(parameterOptions(rows, selected, 'gwl').map((option) => option.value)).toEqual([1.5, 2]);
    const next = changeParameter(rows, selected, 'gwl', valueKey(2));
    expect(next).toEqual(rows[1].parameters);
    expect(parameterOptions(rows, next, 'slr').map((option) => option.value)).toEqual([0.5]);
    expect(changeParameter(rows, next, 'member', valueKey('b'))).toEqual(rows[2].parameters);
    expect(selectParameters([], selected)).toBeNull();
  });

  it('retains a valid selection across hazard changes and falls back to a real combination', () => {
    expect(selectParameters(rows, { slr: 0.5, gwl: 2, member: 'a' })).toBe(rows[1].parameters);
    const other = [{ hazard: 'heat', parameters: { gwl: 3 } }];
    expect(selectParameters(other, rows[1].parameters)).toEqual({ gwl: 3 });
    expect(selectParameters(rows, { gwl: 2, slr: 999 })).toEqual(rows[1].parameters);
  });

  it('keeps scenarios scoped to the selected hazard even when parameters match', () => {
    const catalogue = [...rows, { ...rows[1], hazard: 'heat' }];
    expect(scenariosForHazard(catalogue, 'flood')).toEqual(rows);
    expect(scenariosForHazard(catalogue, 'heat')).toEqual([catalogue[3]]);
    expect(scenariosForHazard(catalogue, 'missing')).toEqual([]);
    expect(scenariosForHazard(catalogue, null)).toEqual([]);
  });

  it('distinguishes JSON values, object key order, and missing values', () => {
    expect(parameterKey({ gwl: 2, slr: 0.5 })).toBe(parameterKey({ slr: 0.5, gwl: 2 }));
    expect(valueKey(1)).not.toBe(valueKey('1'));
    expect(valueKey(undefined)).not.toBe(valueKey(null));
    const nested = [{ hazard: 'flood', parameters: { config: { a: [1, '1'] } } }];
    expect(selectParameters(nested, { config: { a: [1, '1'] } })).toEqual(nested[0].parameters);
  });

  it('keeps fixed result dimensions outside the parameter set', () => {
    const result = selectResult(rows, rows[1].parameters);
    expect(scenarioDimensions(result)).toEqual({
      hazard: 'flood',
      parameters: { gwl: 2, slr: 0.5, member: 'a' },
    });
    const adaptations = [
      {
        hazard: 'flood',
        parameters: { gwl: 2 },
        adaptation_name: 'Wall',
        adaptation_protection_level: 50,
      },
    ];
    expect(scenarioDimensions(selectResult(adaptations, { gwl: 2 }))).toEqual(adaptations[0]);
    const otherOption = {
      ...adaptations[0],
      adaptation_name: 'Raise',
      adaptation_protection_level: 100,
    };
    expect(
      selectResult(
        [...adaptations, otherOption],
        { gwl: 2 },
        {
          adaptation_name: 'Raise',
          adaptation_protection_level: 50,
        },
      ),
    ).toEqual(otherOption);
  });
});
