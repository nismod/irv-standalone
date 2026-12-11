# ADR 0005: Domain layers and hazard scenarios

- Status: Accepted
- Date: 2026-12-11

## Context

Hazards and exposures describe what the data represents. Raster and feature
layers describe how the app presents it. A landslide susceptibility zone can
use vector tiles, and a population exposure grid can use raster tiles. Damage
results can also be available before the corresponding map layer is published.
[Issue #206](https://github.com/nismod/irv-standalone/issues/206)

Damage rows previously carried a hazard string and a parameter set. Several
hazards can share the same parameters, while each result still needs to
identify the hazard it describes.

## Decision

Give `Hazard` and `ExposureLayer` stable codes and optional one-to-one links
to `LayerIdentity`. Either role can link to a feature or raster layer.
`LayerIdentity` holds the dataset assignment, and the presentation layer
supplies display settings. Damage access checks use the linked presentation's
dataset alongside the existing hazard access rules. A linked presentation
without a dataset blocks access to its hazard results for every user.
[ADR 0001](0001-layer-identities-and-datasets.md)

Use `HazardScenario` to link a hazard to a reusable `ModelParameterSet`. Each
pair identifies one scenario. Expected damage and return-period damage rows
reference the scenario and are keyed by scenario, feature, and protection
standard or return period, respectively. The API exposes the hazard code and
parameter values and uses the existing sequence-backed result IDs for detail
lookups. [ADR 0003](0003-model-scenario-selection.md)

## Consequences

The schema can represent vector hazards and raster exposures. Map overlays
still use the existing rendering paths. This decision covers damage scenario
identity. Parameter storage, damage quantiles, and adaptation interventions
can be decided independently.

Migration `map.0037` links the existing rasters assigned to hazard datasets and
registers exposure layers from existing classifications. It creates hazard
records for result codes without overlays and backfills scenario references
while preserving damage rows and IDs. Feature layers that represent hazards
can be linked to their hazard records in Django admin. Pause app and ETL
writers during the upgrade while it rebuilds the damage keys.
[Upgrade and fixture reseeding](../README.md#infrastructure-tree-and-layers)
