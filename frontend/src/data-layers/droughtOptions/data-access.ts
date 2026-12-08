import { FieldSpec } from '@nismod/irv-lib/data-map/view-layers';
import { featureProperty } from '@nismod/irv-lib/deck/props/data-source';

function getDroughtPropertyKey(field: string, rcp?: string) {
  return `${field}${rcp ? `__rcp_${rcp}` : ''}`;
}

export function getDroughtDataAccessor(fieldSpec: FieldSpec) {
  if (fieldSpec == null) return null;

  const { field, fieldDimensions } = fieldSpec;

  return featureProperty(getDroughtPropertyKey(field, String(fieldDimensions?.rcp ?? '')));
}
