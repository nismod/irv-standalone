# ADR 0006: Undefended expected damage

- Status: Accepted
- Date: 2026-12-11

## Context

Future risk models omit protection standard. Earlier models could supply a
baseline result and several defended variants for the same asset and hazard
scenario. Protection standard was part of the expected-damage key and the
scenario controls. [ADR 0003](0003-model-scenario-selection.md) ·
[ADR 0005](0005-domain-layers-and-hazard-scenarios.md)

## Decision

Store one undefended expected-damage result per hazard scenario and feature.
Match expected damage by scenario and feature in the database and API.
All Hazards totals use one matching scenario per selected hazard. Return-period
damage retains its return period, and adaptation uses its option and protection
level.

## Consequences

Migration `map.0038` preserves the values and IDs of standard-0 results and
discards defended variants. It stops before deleting rows if any affected pair
has only defended results. Recovering discarded rows after upgrade requires a
backup. [Upgrade instructions](../README.md#infrastructure-tree-and-layers)

Risk and the asset list use the selected hazard and model parameters.
Expected-damage requests accept an omitted protection standard or the legacy
value `0`. Other values return HTTP 400. The Jamaica importer reads
undefended columns from legacy files.
