# ADR 0007: Protection standard as a model parameter

- Status: Accepted
- Date: 2026-12-11
- Amends: [ADR 0006](0006-undefended-expected-damage.md)

## Context

There are no legacy production clients that need the top-level
`protection_standard` expected-damage dimension. If the old Jamaica app is
migrated in future, protection standard will be a model parameter like
`epoch` or `rcp`.

## Decision

Remove the compatibility behavior in ADR 0006 that accepted top-level
`protection_standard: 0`. Expected-damage requests reject that dimension with
HTTP 400 whenever it is present, regardless of its value.

Models that vary by protection standard represent it inside `parameters`.
It participates in scenario discovery and exact parameter-set matching like
any other model parameter, without a dedicated result field or control.

## Consequences

Requests that omit the top-level field continue to work. Requests that include
it receive an error directing them to `parameters`, rather than silently
receiving results for a different scenario. Migration `map.0038` and the
Jamaica importer's selection of undefended source columns remain as recorded
in ADR 0006.
