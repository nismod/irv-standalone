# ADR 0011: Intervention-based adaptation results

- Status: Accepted
- Date: 2026-12-17

## Context

The previous adaptation result table combined an adaptation description with
feature, hazard, parameter, cost, and avoided-damage values. It did not
represent a concrete intervention and its protected features separately, or
store the post-intervention damage distribution. The richer proposal in
[Issue #206](https://github.com/nismod/irv-standalone/issues/206) requires
reusable adaptation assumptions, concrete interventions, and results that can
be compared with baseline damage scenarios.

There are no populated deployments to migrate. Existing interim adaptation
rows can be discarded and synthetic fixtures regenerated. The existing
avoided economic loss (EAEL) output is not part of the new adaptation model.

## Decision

Represent adaptation with separate kinds, interventions, protection links,
post-intervention damages, and cost-benefit results:

- `AdaptationKind` describes a reusable measure and its assumptions. It links
  to applicable feature layers and hazards. `AdaptationKindCosts` stores unit
  cost assumptions, including units, recurrence, and currency year.
- `AdaptationIntervention` represents a concrete implementation of a kind,
  with optional geometry and intervention-level `cost_npv`.
- `AdaptationProtection` links an intervention to each feature it protects.
- `AdaptationDamagesExpected` and `AdaptationDamagesRP` store the
  post-intervention damage quantiles for a feature, intervention, and single
  `HazardScenario`; return-period results also store the return period.
- `AdaptationCostBenefit` stores scenario-specific `cost_npv` and `benefit_npv`
  for an intervention and feature. Avoided direct damage is calculated by
  comparing baseline and post-intervention median expected damage.

Adaptation results remain scoped to one hazard scenario and its model
parameters. EAEL is not stored or offered as an avoided adaptation measure.
The cost-benefit ratio uses avoided direct damage divided by adaptation cost.

Migration `map.0048` replaces the interim adaptation schema and deliberately
discards its adaptation rows. Synthetic adaptations are regenerated with
`seed_synthetic_results`. Updating the legacy avoided-damage ETL importers is
deferred until their input and output shapes are redesigned for this schema.

## Consequences

Adaptation kinds can be reused across concrete interventions, while protection
links identify the features affected by each intervention. Post-intervention
damage distributions are available alongside baseline scenarios, allowing
avoided direct damages to be derived from comparable records. Unit cost
assumptions, intervention NPV cost, and scenario-specific result costs remain
separate values with distinct meanings.

The migration is not data-preserving; existing adaptation rows must be
regenerated. Until the ETL importers are updated, the backend can use synthetic
adaptation fixtures but cannot load the retired ETL result shape. Adding EAEL
back would require post-intervention EAEL data and corresponding API and UI
support.
