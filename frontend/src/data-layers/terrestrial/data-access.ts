import { FieldSpec } from '@nismod/irv-lib/data-map/view-layers';
import { featureProperty } from '@nismod/irv-lib/deck/props/data-source';
import { Accessor } from '@nismod/irv-lib/deck/props/getters';

export function getSolutionsDataAccessor(fieldSpec: FieldSpec): Accessor<string> {
  return fieldSpec && featureProperty(fieldSpec.field);
}
