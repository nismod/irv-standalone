"""Load return-period damages from Jamaica Parquet files."""

import re
import sys
from itertools import zip_longest
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path("scripts").resolve()))
import django_runtime  # noqa: F401
from damage_quantile_input import QUANTILE_SUFFIXES, integer_dimension, parse_quantile_values
from map.damage_quantiles import DAMAGE_QUANTILE_FIELDS
from map.models import DamagesRp
from result_import import import_results


RP_COLUMN = re.compile(
    r"^(\w+)__rp_(\d+)__rcp_([\w.]+)__epoch_(\d+)__?conf_([^_]+)(?:_+(\w+))?$"
)
OTHER_FIELDS = ("exposure", "loss_amin", "loss_mean", "loss_amax")
RP_VALUE_FIELDS = (*DAMAGE_QUANTILE_FIELDS, *OTHER_FIELDS)


def damage_columns(column_names):
    groups = {}
    for name in column_names:
        if "__rp_" not in name:
            continue
        match = RP_COLUMN.fullmatch(name)
        if not match:
            raise ValueError(f"Unrecognized return-period damage column: {name}")
        hazard, rp, rcp, epoch, conf, statistic = match.groups()
        if statistic in ("amin", "mean", "amax"):
            # Quantile exports may still carry their original summaries.
            continue
        if statistic not in (*QUANTILE_SUFFIXES, "estimated"):
            raise ValueError(f"Unrecognized return-period damage statistic: {name}")
        key = (hazard, int(rp), rcp, int(epoch), conf)
        if int(rp) <= 0:
            raise ValueError(f"Return period must be positive: {name}")
        columns = groups.setdefault(key, {})
        if statistic in columns:
            raise ValueError(f"Duplicate return-period damage statistic: {name}")
        columns[statistic] = name
    if not groups:
        raise ValueError("No return-period damage quantile columns found in source")
    for key, columns in groups.items():
        if not set(QUANTILE_SUFFIXES).issubset(columns):
            raise ValueError(f"Missing return-period damage quantile columns for {key}")
    return groups


def parse_quantile_batch(batch, groups):
    for row in batch.to_pylist():
        if row["uid"] is None:
            raise ValueError("Return-period source has missing feature IDs")
        feature_id = integer_dimension(row["uid"], "Feature ID")
        for dimensions, columns in groups.items():
            key = (feature_id, *dimensions)
            values = parse_quantile_values(
                [row[columns[suffix]] for suffix in QUANTILE_SUFFIXES],
                row.get(columns.get("estimated")), key,
            )
            if values is not None:
                yield key, values


def result_row(key, values):
    uid, hazard, rp, rcp, epoch, confidence = key
    parameters = {"rcp": rcp, "epoch": epoch}
    if confidence != "None":
        parameters["confidence"] = confidence
    return parameters, dict(feature_id=uid, hazard=hazard, rp=rp, **values)


def yield_return_period_quantiles(damage_fname):
    with open(damage_fname, "rb") as file, pq.ParquetFile(file) as source:
        groups = damage_columns(source.schema_arrow.names)
        columns = [column for group in groups.values() for column in group.values()]
        for batch in source.iter_batches(batch_size=100, columns=["uid", *columns]):
            for key, values in parse_quantile_batch(batch, groups):
                yield result_row(key, values)


def yield_return_period_damages(exposure_fname, damage_fname, loss_fname):
    with (
        open(exposure_fname, "rb") as exposure_file,
        open(damage_fname, "rb") as damage_file,
        open(loss_fname, "rb") as loss_file,
        pq.ParquetFile(exposure_file) as exposure,
        pq.ParquetFile(damage_file) as damage,
        pq.ParquetFile(loss_file) as loss,
    ):
        groups = damage_columns(damage.schema_arrow.names)
        batches = (source.iter_batches(batch_size=100) for source in (exposure, damage, loss))
        for exp_batch, dmg_batch, loss_batch in zip_longest(*batches):
            if exp_batch is None or dmg_batch is None or loss_batch is None:
                raise ValueError("Exposure, damage and loss files have different row counts")
            uids = [batch.column("uid").to_pylist() for batch in (exp_batch, dmg_batch, loss_batch)]
            if not uids[0] == uids[1] == uids[2]:
                raise ValueError("Exposure, damage and loss files have different UID order")

            exp_df = parse_rp_damage_batch(exp_batch).rename(columns={"none": "exposure"})
            loss_df = parse_rp_damage_batch(loss_batch).rename(columns={
                "amin": "loss_amin", "mean": "loss_mean", "amax": "loss_amax",
            })
            other = {}
            for row in exp_df.join(loss_df, how="outer").fillna(0).reset_index().itertuples():
                key = (int(row.uid), row.hazard, int(row.rp), row.rcp, int(row.epoch), row.conf)
                other[key] = {field: getattr(row, field, 0) for field in OTHER_FIELDS}

            for key, quantiles in parse_quantile_batch(dmg_batch, groups):
                separate_values = other.pop(key, None)
                if separate_values is None:
                    separate_values = dict.fromkeys(OTHER_FIELDS, 0)
                yield result_row(key, {**quantiles, **separate_values})
            if other:
                raise ValueError(f"Missing direct-damage estimate status for {next(iter(other))}")


def parse_rp_damage_batch(batch):
    data = batch.to_pandas()
    data_cols = [column for column in batch.schema.names if "__rp_" in column]
    if not data_cols:
        raise ValueError("No result columns found in source")
    if data["uid"].isna().any():
        raise ValueError("Return-period source has missing feature IDs")

    melted = data.melt(id_vars="uid", value_vars=data_cols).query("value > 0").reset_index(drop=True)
    meta = melted.variable.str.extract(RP_COLUMN)
    meta.columns = ["hazard", "rp", "rcp", "epoch", "conf", "var"]
    if meta[["hazard", "rp", "rcp", "epoch", "conf"]].isna().any().any():
        raise ValueError("Unrecognized return-period result column name")
    meta["var"] = meta["var"].fillna("none")
    if not meta["var"].isin(["none", "amin", "mean", "amax"]).all():
        raise ValueError("Unrecognized return-period result statistic")
    return (
        melted.join(meta)
        .drop(columns="variable")
        .pivot(index=["uid", "hazard", "rp", "rcp", "epoch", "conf"], columns="var", values="value")
    )


if __name__ == "__main__":
    inputs = snakemake.input
    import_results(
        DamagesRp, "damages_rp", ["scenario", "feature", "rp"], RP_VALUE_FIELDS,
        yield_return_period_damages(inputs.exposure, inputs.damage, inputs.loss),
    )

    with open(str(snakemake.output), "w") as output:
        output.write(f"Loaded to database.\n\nFrom:\n{inputs}\n\n")
