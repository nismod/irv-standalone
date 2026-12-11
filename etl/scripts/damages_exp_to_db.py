"""Load expected damages from a single file to database
"""
import re

import pyarrow.parquet as pq

import sys
from pathlib import Path
sys.path.insert(0, str(Path("scripts").resolve()))
import django_runtime  # noqa: F401
from map.models import DamagesExpected
from result_import import import_results


def yield_expected_damages(expected_fname):
    """Generate ExpectedDamage database model objects, reading through
    potentially very large parquet files in row batches.
    """
    with open(expected_fname, "rb") as source:
        pf = pq.ParquetFile(source)
        batch_size = 100
        batches = pf.iter_batches(batch_size)

        for batch in batches:
            batch_df = parse_exp_damage_batch(batch)
            for row in batch_df.itertuples():
                yield ({"rcp": str(row.rcp), "epoch": int(row.epoch)}, dict(
                    feature_id=int(row.uid), hazard=str(row.hazard),
                    ead_amin=row.ead_amin, ead_mean=row.ead_mean, ead_amax=row.ead_amax,
                    eael_amin=row.eael_amin, eael_mean=row.eael_mean, eael_amax=row.eael_amax,
                ))



def parse_exp_damage_batch(batch):
    """Parse a parquet (arrow) row batch to pandas"""
    data = batch.to_pandas()
    data_cols = [
        col for col in batch.schema.names
        if re.fullmatch(r"(ead|eael)_undefended_(amin|mean|amax)", col, re.IGNORECASE)
    ]
    if not data_cols:
        raise ValueError("No undefended expected damage columns found in source")

    id_vars = ["uid", "hazard", "rcp", "epoch"]
    if data[id_vars].isna().any().any():
        raise ValueError("Expected damage source has missing scenario or feature IDs")

    data = (
        data.melt(id_vars=id_vars, value_vars=data_cols)
        .query("value > 0")
    )
    data["metric"] = data["variable"].str.lower().str.replace("_undefended_", "_", regex=False)
    data = data.pivot(index=id_vars, columns="metric", values="value").fillna(0)

    # ensure all columns are present - may be missing in case the data didn't
    # have any non-zero values in this batch
    expected_columns = [
        "ead_amin",
        "ead_mean",
        "ead_amax",
        "eael_amin",
        "eael_mean",
        "eael_amax",
    ]
    ensure_columns(data, expected_columns)

    return data.reset_index()


def ensure_columns(data, expected_columns):
    for col in expected_columns:
        if col not in data.columns:
            data[col] = 0
    return data


if __name__ == "__main__":
    try:
        input = snakemake.input
        expected = snakemake.input.expected
        layer = snakemake.wildcards.layer
        output = snakemake.output
    except NameError:
        print("Expected to run from snakemake")
        exit()

    import_results(
        DamagesExpected, "damages_expected",
        ["scenario", "feature"],
        ["ead_amin", "ead_mean", "ead_amax", "eael_amin", "eael_mean", "eael_amax"],
        yield_expected_damages(expected),
    )

    with open(str(output), "w") as fh:
        fh.write(f"Loaded to database.\n\n")
        fh.write(f"From:\n{input}\n\n")
