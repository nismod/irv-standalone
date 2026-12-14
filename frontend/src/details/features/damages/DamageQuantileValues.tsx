import { numFormat } from '@nismod/irv-lib/helpers';
import type { DamageQuantiles } from 'data-layers/assets/damage-quantiles';

export function DamageQuantileValues({ damage }: { damage: DamageQuantiles }) {
  if (damage.damage_q50 == null) return <>–</>;

  return (
    <>
      P50 {numFormat(damage.damage_q50)}
      <br />
      P25–P75 {numFormat(damage.damage_q25)}–{numFormat(damage.damage_q75)}
      <br />
      P05–P95 {numFormat(damage.damage_q05)}–{numFormat(damage.damage_q95)}
    </>
  );
}
