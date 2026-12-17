# Database entity relationship diagram

This diagram reflects the current Django model definitions in `irvapp/map/models/`, `irvapp/raster/models.py`, and `irvapp/content/models.py`. Django's built-in `auth.Group` is shown because datasets reference it. Unmanaged/external tables and implicit tree-query fields are omitted. Entity attributes are abbreviated to keep the diagram readable.

```mermaid
erDiagram
    LAYER_IDENTITY ||--o| FEATURE_LAYER : "identity (PK/FK)"
    LAYER_IDENTITY ||--o| RASTER_LAYER : "identity (PK/FK)"
    LAYER_IDENTITY o|--o| HAZARD : presentation
    LAYER_IDENTITY o|--o| EXPOSURE_LAYER : presentation
    DATASET o|--o{ LAYER_IDENTITY : dataset
    RASTER_TILE_SOURCE ||--o{ RASTER_LAYER : tile_source
    FEATURE_LAYER ||--o{ FEATURE : layer
    FEATURE_LAYER o|--o| FEATURE_LAYER_STYLE : feature_layer
    INFRASTRUCTURE_TREE o|--o| FEATURE_LAYER : feature_layer
    INFRASTRUCTURE_TREE o|--o{ INFRASTRUCTURE_TREE : parent
    DATASET }o--o{ AUTH_GROUP : access_groups

    HAZARD ||--o{ HAZARD_SCENARIO : hazard
    MODEL_PARAMETER_SET ||--o{ HAZARD_SCENARIO : parameter_set
    ADAPTATION_KIND ||--o{ ADAPTATION_KIND_COSTS : costs
    ADAPTATION_KIND ||--o{ ADAPTATION_INTERVENTION : interventions
    ADAPTATION_KIND ||--o{ ADAPTATION_KIND_ASSET_TYPES : asset_types
    FEATURE_LAYER ||--o{ ADAPTATION_KIND_ASSET_TYPES : asset_type
    ADAPTATION_KIND ||--o{ ADAPTATION_KIND_HAZARDS_PROTECTED : hazards
    HAZARD ||--o{ ADAPTATION_KIND_HAZARDS_PROTECTED : hazard
    ADAPTATION_INTERVENTION ||--o{ ADAPTATION_PROTECTION : protection
    FEATURE ||--o{ ADAPTATION_PROTECTION : protected_feature
    ADAPTATION_INTERVENTION ||--o{ ADAPTATION_DAMAGES_EXPECTED : expected_damages
    ADAPTATION_INTERVENTION ||--o{ ADAPTATION_DAMAGES_RP : return_period_damages
    ADAPTATION_INTERVENTION ||--o{ ADAPTATION_COST_BENEFIT : results
    FEATURE ||--o{ ADAPTATION_DAMAGES_EXPECTED : feature
    FEATURE ||--o{ ADAPTATION_DAMAGES_RP : feature
    FEATURE ||--o{ ADAPTATION_COST_BENEFIT : feature
    HAZARD_SCENARIO ||--o{ ADAPTATION_DAMAGES_EXPECTED : scenario
    HAZARD_SCENARIO ||--o{ ADAPTATION_DAMAGES_RP : scenario
    HAZARD_SCENARIO ||--o{ ADAPTATION_COST_BENEFIT : scenario
    FEATURE ||--o{ DAMAGES_EXPECTED : feature
    HAZARD_SCENARIO ||--o{ DAMAGES_EXPECTED : scenario
    FEATURE ||--o{ DAMAGES_RP : feature
    HAZARD_SCENARIO ||--o{ DAMAGES_RP : scenario

    PAGE ||--o{ MARKDOWN_BLOCK : page
    PAGE ||--o{ LOGO : page

    LAYER_IDENTITY {
        string id PK
        string kind
        string dataset_id
    }
    HAZARD {
        string code PK
        string presentation_id FK
    }
    EXPOSURE_LAYER {
        string code PK
        string presentation_id FK
    }
    FEATURE_LAYER {
        string layer_name PK
        string identity_kind
        string sector
        string subsector
        string asset_type
        int stacking_order
        int display_order
    }
    RASTER_LAYER {
        string id PK
        string identity_kind
        bigint tile_source_id
        string label
        string quantity
        string unit
        string license
        string color_scheme
        json color_range
        int stacking_order
        int display_order
    }
    FEATURE {
        bigint id PK
        string string_id
        string layer
        string sublayer
        json properties
        geometry geom
    }
    DATASET {
        string id PK
        string label
        string group
        string license
    }
    AUTH_GROUP {
        int id PK
        string name
    }
    RASTER_TILE_SOURCE {
        bigint id PK
        string description
        json keys
        string database
        string path_template
    }
    INFRASTRUCTURE_TREE {
        string node_id PK
        string node_name
        string parent_id
        string feature_layer_id
    }
    MODEL_PARAMETER_SET {
        bigint id PK
        string model_type
        text canonical_key
        jsonb parameters
    }
    HAZARD_SCENARIO {
        bigint id PK
        string hazard_id FK
        bigint parameter_set_id FK
    }
    ADAPTATION_KIND {
        bigint id PK
        string name
        float standard_of_protection
        float damage_curve_scale_damage_fraction
        float damage_curve_shift_intensity
        float return_period_truncate
    }
    ADAPTATION_KIND_COSTS {
        bigint id PK
        bigint adaptation_kind_id FK
        float cost
        string cost_units
        int recurrence_years
        int currency_year
    }
    ADAPTATION_KIND_ASSET_TYPES {
        bigint id PK
        bigint adaptation_kind_id FK
        string asset_type_id FK
    }
    ADAPTATION_KIND_HAZARDS_PROTECTED {
        bigint id PK
        bigint adaptation_kind_id FK
        string hazard_id FK
    }
    ADAPTATION_INTERVENTION {
        bigint id PK
        bigint adaptation_kind_id FK
        geometry geometry
        float cost_npv
    }
    ADAPTATION_PROTECTION {
        bigint id PK
        bigint intervention_id FK
        bigint feature_id FK
    }
    ADAPTATION_DAMAGES_EXPECTED {
        bigint id PK
        bigint intervention_id FK
        bigint feature_id FK
        bigint scenario_id FK
        float damage_q05
        float damage_q25
        float damage_q50
        float damage_q75
        float damage_q95
    }
    ADAPTATION_DAMAGES_RP {
        bigint id PK
        bigint intervention_id FK
        bigint feature_id FK
        bigint scenario_id FK
        int rp
        float damage_q05
        float damage_q25
        float damage_q50
        float damage_q75
        float damage_q95
    }
    ADAPTATION_COST_BENEFIT {
        bigint id PK
        bigint intervention_id FK
        bigint feature_id FK
        bigint scenario_id FK
        float cost_npv
        float benefit_npv
    }
    DAMAGES_EXPECTED {
        bigint id
        bigint scenario_id PK
        bigint feature_id PK
        float damage_q05
        float damage_q25
        float damage_q50
        float damage_q75
        float damage_q95
    }
    DAMAGES_RP {
        bigint id
        bigint scenario_id PK
        bigint feature_id PK
        int rp PK
        float exposure
        float damage_q05
        float damage_q25
        float damage_q50
        float damage_q75
        float damage_q95
    }
    SYNTHETIC_DATA_RUN {
        string name PK
        datetime created_at
        json config
        json result_ids
        json parameter_set_ids
    }
    MAP_CONFIG {
        string config_name PK
        string config_value
        string config_type
    }
    FEATURE_LAYER_STYLE {
        string layer_id PK
        string feature_layer_id
        string label
        string style_type
        string color
        int min_zoom
    }
    PAGE {
        string name PK
        string title
        string background_image
        text background_credit
    }
    MARKDOWN_BLOCK {
        bigint id PK
        string page_id
        string slot
        string title
        text markdown
    }
    LOGO {
        bigint id PK
        string page_id
        string slot
        string name
        string image
        string link
        int height
        int position
    }
```

Layer identities are shared IDs with one-to-one subtype rows. The database constrains `identity_kind` to the corresponding subtype. A hazard or exposure can link to either subtype. Feature layer styles retain their original ID until a matching feature layer is available, and linked IDs must match.

Result tables use composite primary keys and have unique sequence-backed `id` values. `HazardScenario` is unique by `(hazard_id, parameter_set_id)`. `ModelParameterSet` stores parameters as a JSONB object and is unique by `(model_type, canonical_key)`. `MarkdownBlock` is unique by `(page_id, slot)`. `SyntheticDataRun` stores result and parameter-set IDs in JSON.

The legacy `adaptation_cost_benefit` table was removed by migration 0046. Migration 0048 replaces the interim adaptation schema and intentionally discards its current adaptation rows because the app has no populated deployments; synthetic adaptation data can then be generated with `seed_synthetic_results`. The legacy avoided-damage adaptation ETL scripts remain deferred and still emit the retired data shape. See [ADR 0011](../adr/0011-intervention-based-adaptation-results.md) for the adaptation model decisions.
