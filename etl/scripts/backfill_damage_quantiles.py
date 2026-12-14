"""Load verified quantiles onto existing damage rows between migrations 0041 and 0042."""

import argparse
import json

import pyarrow.parquet as pq

import django_runtime  # noqa: F401
from django.db import connection, transaction
from django.db.migrations.recorder import MigrationRecorder

from damage_quantile_input import integer_dimension, parse_quantile_values
from damages_exp_to_db import yield_expected_damages
from damages_rp_to_db import yield_return_period_quantiles
from map.damage_quantiles import DAMAGE_QUANTILE_FIELDS
from map.model_parameters import canonical_parameter_key
from map.models import DamagesExpected, DamagesRp, HazardScenario, ModelParameterSet


PROGRESS_INTERVAL = 100_000


def backfill_rows(path, return_period):
    with open(path, "rb") as file, pq.ParquetFile(file) as source:
        names = source.schema_arrow.names
        if "parameters" in names:
            yield from normalized_rows(source, names, return_period)
            return
    if return_period:
        yield from yield_return_period_quantiles(path)
    else:
        yield from yield_expected_damages(path, quantiles_only=True)


def normalized_rows(source, names, return_period):
    required = {"uid", "hazard", "parameters", *DAMAGE_QUANTILE_FIELDS}
    if return_period:
        required.add("rp")
    if missing := required - set(names):
        raise ValueError(f"Missing damage backfill columns: {', '.join(sorted(missing))}")
    columns = sorted((required | {"estimated"}) & set(names))
    for batch in source.iter_batches(columns=columns):
        for row in batch.to_pylist():
            feature_id = integer_dimension(row["uid"], "Feature ID")
            hazard = row["hazard"]
            if not isinstance(hazard, str) or not hazard:
                raise ValueError(f"Missing hazard code for feature {feature_id}")
            try:
                parameters = json.loads(row["parameters"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid model parameter JSON for feature {feature_id}") from exc
            if not isinstance(parameters, dict):
                raise ValueError(f"Expected a model parameter object for feature {feature_id}")
            values = dict(feature_id=feature_id, hazard=hazard)
            if return_period:
                rp = integer_dimension(row["rp"], "Return period")
                if rp <= 0:
                    raise ValueError(f"Return period must be positive for feature {feature_id}")
                values["rp"] = rp
            quantiles = parse_quantile_values(
                [row[field] for field in DAMAGE_QUANTILE_FIELDS], row.get("estimated"), values,
            )
            if quantiles is None:
                raise ValueError(f"Missing direct-damage estimate status for {values}")
            yield parameters, {**values, **quantiles}


def backfill_table(cursor, model, paths, return_period=False):
    table = model._meta.db_table
    quote = connection.ops.quote_name
    result_table = quote(table)
    staging = quote(f"backfill_{table}")
    scenario_table = quote(HazardScenario._meta.db_table)
    parameter_table = quote(ModelParameterSet._meta.db_table)
    dimensions = ["hazard", "canonical_key", "feature_id"]
    if return_period:
        dimensions.append("rp")
    quantiles = ", ".join(DAMAGE_QUANTILE_FIELDS)
    columns = ", ".join([*dimensions, *DAMAGE_QUANTILE_FIELDS])
    quantile_schema = ", ".join(f"{field} double precision" for field in DAMAGE_QUANTILE_FIELDS)
    rp_schema = "rp integer NOT NULL," if return_period else ""
    print(f"{table}: staging {len(paths)} input file(s)", flush=True)
    cursor.execute(f"""
        CREATE TEMP TABLE {staging} (
            hazard text NOT NULL,
            canonical_key text NOT NULL,
            feature_id bigint NOT NULL,
            {rp_schema} {quantile_schema},
            PRIMARY KEY ({', '.join(dimensions)})
        ) ON COMMIT DROP
    """)
    with cursor.copy(f"COPY {staging} ({columns}) FROM STDIN") as copy:
        for path in paths:
            print(f"{table}: reading {path}", flush=True)
            count = 0
            for count, (parameters, values) in enumerate(backfill_rows(path, return_period), start=1):
                key = (values["hazard"], canonical_parameter_key(parameters), values["feature_id"])
                if return_period:
                    key = (*key, values["rp"])
                copy.write_row((*key, *(values[field] for field in DAMAGE_QUANTILE_FIELDS)))
                if count % PROGRESS_INTERVAL == 0:
                    print(f"{table}: staged rows from {path} ({count:,} so far)", flush=True)
            print(f"{table}: finished reading {path} ({count:,} staged)", flush=True)
    print(f"{table}: matching staged rows to existing results", flush=True)
    cursor.execute(f"ANALYZE {staging}")
    source = f"""
        {staging} AS source
        LEFT JOIN {parameter_table} AS parameters
            ON parameters.model_type = %s AND parameters.canonical_key = source.canonical_key
        LEFT JOIN {scenario_table} AS scenario
            ON scenario.parameter_set_id = parameters.id AND scenario.hazard_id = source.hazard
    """
    match = "result.scenario_id = scenario.id AND result.feature_id = source.feature_id"
    if return_period:
        match += " AND result.rp = source.rp"
    cursor.execute(f"""
        SELECT {', '.join(f'source.{dimension}' for dimension in dimensions)}, count(*) OVER ()
        FROM {source}
        LEFT JOIN {result_table} AS result ON {match}
        WHERE result.scenario_id IS NULL
        LIMIT 10
    """, [table])
    unmatched = cursor.fetchall()
    print(f"{table}: updating matched results", flush=True)
    cursor.execute(f"""
        UPDATE {result_table} AS result
        SET ({quantiles}) = ROW({', '.join(f'source.{field}' for field in DAMAGE_QUANTILE_FIELDS)}),
            quantiles_loaded = TRUE
        FROM {source}
        WHERE {match}
    """, [table])
    updated = cursor.rowcount
    cursor.execute(f"SELECT count(*) FROM {result_table} WHERE NOT quantiles_loaded")
    uncovered, = cursor.fetchone()
    print(f"{table}: {updated:,} matched rows, {uncovered:,} rows still uncovered", flush=True)
    if unmatched:
        print(f"{table}: {unmatched[0][-1]:,} unmatched source keys, sample {[row[:-1] for row in unmatched]}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", action="append", default=[], metavar="PARQUET")
    parser.add_argument("--return-period", action="append", default=[], metavar="PARQUET")
    options = parser.parse_args()
    if not options.expected and not options.return_period:
        parser.error("Supply at least one expected or return-period Parquet input")

    with transaction.atomic(), connection.cursor() as cursor:
        migrations = MigrationRecorder(connection).applied_migrations()
        if ("map", "0041_add_damage_quantiles") not in migrations or (
            "map", "0042_require_damage_quantiles"
        ) in migrations:
            parser.error("The database must be at map migration 0041")
        print("Waiting for damage table write locks", flush=True)
        cursor.execute("LOCK TABLE damages_expected, damages_rp IN SHARE ROW EXCLUSIVE MODE")
        backfill_table(cursor, DamagesExpected, options.expected)
        backfill_table(cursor, DamagesRp, options.return_period, return_period=True)
    print("Damage quantile backfill committed", flush=True)


if __name__ == "__main__":
    main()
