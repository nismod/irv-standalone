# ADR 0008: Model parameter sets as JSONB

- Status: Accepted
- Date: 2026-12-14

## Context

Different risk models use different parameters, such as epoch, sea-level
rise, or global warming level. The API returns complete parameter objects,
and result lookups already identify a set by its model type and canonical key.
The former schema stored each named value in a separate row, so reads had to
reassemble the object and writers had to insert its values separately.
[Issue #206](https://github.com/nismod/irv-standalone/issues/206) ·
[ADR 0003](0003-model-scenario-selection.md)

## Decision

Store each set as a non-null JSONB object in `model_parameter_set.parameters`
and drop the `model_parameter` table. Keep the reusable set IDs and their
relationships to hazard scenarios and results. Create the object and its
canonical key together in one insert. [ADR 0005](0005-domain-layers-and-hazard-scenarios.md)

Keep `(model_type, canonical_key)` unique and use it for exact matching of
complete parameter sets. Object key order is immaterial, numeric `2` and `2.0`
match, and the string `"2"` remains distinct. An explicit JSON `null` also
remains distinct from an omitted key.

## Consequences

The API reads the stored object directly. PostgreSQL enforces the object
shape, while specific parameter names and types can vary by model. The
canonical key duplicates the object in normalized form, so writes check that
the key and contents agree when reusing a set. Reports that filter or sort by
individual parameter values may need typed expressions and indexes.

Migration `map.0039` reports when backfill and validation start and how many
sets each step processed. It repairs canonical keys affected by the old
conversion of large floats to integers. Other mismatches and duplicate keys
abort the migration before the old table is dropped. Migration `map.0040`
applies the same repair to databases that already ran the original JSONB
migration. Rollback reconstructs the child rows from JSONB and retains
corrected keys. Both directions preserve parameter-set IDs and result
references.
[Upgrade and rollback instructions](../README.md#infrastructure-tree-and-layers)
