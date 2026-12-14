export const damageQuantileFields = [
  'damage_q05',
  'damage_q25',
  'damage_q50',
  'damage_q75',
  'damage_q95',
] as const;

export type DamageQuantile = (typeof damageQuantileFields)[number];
export type DamageQuantiles = Partial<Record<DamageQuantile, number | null>>;

export const defaultDamageQuantile: DamageQuantile = 'damage_q50';

export function damageQuantileLabel(field: string) {
  return damageQuantileFields.find((quantile) => quantile === field)?.replace('damage_q', 'P');
}

export const damageQuantileOptions = damageQuantileFields.map((value) => ({
  value,
  label: damageQuantileLabel(value),
}));
