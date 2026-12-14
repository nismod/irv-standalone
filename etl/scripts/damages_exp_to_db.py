"""Load expected damages from a Jamaica Parquet file."""

import sys
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path("scripts").resolve()))
import django_runtime  # noqa: F401
from damage_quantile_input import QUANTILE_SUFFIXES, integer_dimension, parse_quantile_values
from map.damage_quantiles import DAMAGE_QUANTILE_FIELDS
from map.models import DamagesExpected
from result_import import import_results


ECONOMIC_LOSS_FIELDS = ("eael_amin", "eael_mean", "eael_amax")
EXPECTED_VALUE_FIELDS = (*DAMAGE_QUANTILE_FIELDS, *ECONOMIC_LOSS_FIELDS)


def yield_expected_damages(expected_fname, *, quantiles_only=False):
    with open(expected_fname, "rb") as file, pq.ParquetFile(file) as source:
        columns = {name.lower(): name for name in source.schema_arrow.names}
        if len(columns) != len(source.schema_arrow.names):
            raise ValueError("Duplicate case-insensitive expected damage column names")
        quantile_names = [f"ead_undefended_{suffix}" for suffix in QUANTILE_SUFFIXES]
        required = {"uid", "hazard", "rcp", "epoch", *quantile_names}
        if missing := required - columns.keys():
            raise ValueError(f"Missing expected damage columns: {', '.join(sorted(missing))}")
        loss_names = {name: name.replace("eael_", "eael_undefended_") for name in ECONOMIC_LOSS_FIELDS}
        names = required | {"ead_undefended_estimated"}
        if not quantiles_only:
            names.update(loss_names.values())
        source_columns = [columns[name] for name in sorted(names & columns.keys())]
        for batch in source.iter_batches(batch_size=100, columns=source_columns):
            for row in batch.to_pylist():
                row = {name.lower(): value for name, value in row.items()}
                if any(row[name] is None for name in ("uid", "hazard", "rcp", "epoch")):
                    raise ValueError("Expected damage source has missing scenario or feature IDs")
                feature_id = integer_dimension(row["uid"], "Feature ID")
                hazard = str(row["hazard"])
                params = {"rcp": str(row["rcp"]), "epoch": integer_dimension(row["epoch"], "Epoch")}
                key = (feature_id, hazard, params)
                values = parse_quantile_values(
                    [row[name] for name in quantile_names], row.get("ead_undefended_estimated"), key,
                )
                losses = {
                    name: row[column] if row.get(column) is not None and row[column] > 0 else 0
                    for name, column in loss_names.items()
                }
                if values is None:
                    if any(losses.values()):
                        raise ValueError(f"Missing direct-damage estimate status for {key}")
                    continue
                if not quantiles_only:
                    values.update(losses)
                yield params, dict(feature_id=feature_id, hazard=hazard, **values)


if __name__ == "__main__":
    import_results(
        DamagesExpected, "damages_expected", ["scenario", "feature"],
        EXPECTED_VALUE_FIELDS, yield_expected_damages(snakemake.input.expected),
    )

    with open(str(snakemake.output), "w") as output:
        output.write(f"Loaded to database.\n\nFrom:\n{snakemake.input}\n\n")
