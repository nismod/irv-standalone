# ADR 0010: Damage quantiles

- Status: Accepted
- Date: 2026-12-14

## Context

Expected annual and return-period damages stored minimum, mean, and maximum
summaries. These statistics do not determine the shape of the underlying
damage distribution or its percentiles. [Issue #206](https://github.com/nismod/irv-standalone/issues/206)

## Decision

Store precomputed direct-damage percentiles in `damage_q05`, `damage_q25`,
`damage_q50`, `damage_q75`, and `damage_q95` on both damage tables. Each set
describes one feature and hazard scenario. Return-period damage also includes
the event return period. Store exposure and economic-loss measures in their
own fields. [ADR 0005](0005-domain-layers-and-hazard-scenarios.md) ·
[ADR 0009](0009-single-hazard-damage-scenarios.md)

The analysis pipeline supplies five finite, nonnegative values in ascending
order, with ties allowed. An explicitly unestimated result has five null
values. Zero is a valid estimate. Feature details, the API, and CSV downloads
expose all five percentiles. Single-hazard maps and rankings default to P50
and allow selection of any of the five percentiles.

## Consequences

Existing rows need a source match before the database can switch to quantiles.
Migration `map.0041` adds the quantile fields. The backfill matches by feature,
hazard, model parameters, and return period where applicable, preserving result
IDs. Migration `map.0042` checks coverage and removes the old direct-damage
summaries, with the expected-damage mean removed in `map.0043`. Restoring the
removed values requires a database backup. [Cutover procedure](../README.md#infrastructure-tree-and-layers)
