# ADR 0009: Single-hazard damage scenarios

- Status: Accepted
- Date: 2026-12-14

## Context

[ADR 0003](0003-model-scenario-selection.md) and
[ADR 0006](0006-undefended-expected-damage.md) allowed the app to sum selected
hazard scenarios. Coastal, river and surface flooding can interact and affect
the same assets. Adding their independently modelled damages can double-count
impacts or misrepresent combined risk.

## Decision

Damage maps and rankings display one named hazard scenario at a time. Requests
for damage or economic-loss values supply the hazard code and its exact model
parameters. The scenario catalogue can list results from several hazards to
populate the picker. Each selectable result corresponds to a single scenario.

This decision supersedes the cross-hazard totals described in ADR 0003 and
ADR 0006. Migration `map.0043` removes the expected-damage mean retained for
those totals. The damage map uses the selected hazard's quantiles and links to
its matching raster when one is available.

## Consequences

Coastal, river and surface flooding results are available as individual
selections. Combined risk would require modelled results that account for the
relationships between the hazards.
