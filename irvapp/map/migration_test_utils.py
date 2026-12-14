from copy import copy

from django.db import migrations


DAMAGE_CUTOVER_MIGRATIONS = {
    ("map", "0042_require_damage_quantiles"),
    ("map", "0043_remove_damage_aggregation_mean"),
}


def rewind_empty_damage_schema(executor, targets):
    """Reach historical schemas before inserting migration test fixtures."""
    plan = executor.migration_plan(targets)
    cutover_steps = [
        migration for migration, backwards in plan
        if backwards and (migration.app_label, migration.name) in DAMAGE_CUTOVER_MIGRATIONS
    ]
    if cutover_steps:
        with executor.connection.cursor() as cursor:
            cursor.execute(
                "SELECT EXISTS (SELECT 1 FROM damages_expected) OR EXISTS (SELECT 1 FROM damages_rp)"
            )
            if cursor.fetchone()[0]:
                raise AssertionError("Damage tables must be empty before preparing a historical test schema")
        for migration in cutover_steps:
            for index, operation in enumerate(migration.operations):
                if isinstance(operation, migrations.RunPython) and not operation.reversible:
                    # Skip the guard only in this executor's empty test database.
                    operation = copy(operation)
                    operation.reverse_code = migrations.RunPython.noop
                    migration.operations[index] = operation
    executor.migrate(targets, plan=plan)
