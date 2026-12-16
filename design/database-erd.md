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
    FEATURE ||--o{ ADAPTATION_COST_BENEFIT : feature
    MODEL_PARAMETER_SET ||--o{ ADAPTATION_COST_BENEFIT : parameter_set
    ADAPTATION_KIND ||--o{ ADAPTATION_KIND_COST : costs
    ADAPTATION_KIND ||--o{ ADAPTATION_INTERVENTION : interventions
    ADAPTATION_KIND }o--o{ FEATURE_LAYER : asset_types
    ADAPTATION_KIND }o--o{ HAZARD : hazards
    ADAPTATION_INTERVENTION }o--o{ FEATURE : protected_features
    ADAPTATION_INTERVENTION ||--o{ ADAPTATION_DAMAGE : damages
    ADAPTATION_INTERVENTION ||--o{ ADAPTATION_COST_BENEFIT_RESULT : results
    FEATURE ||--o{ ADAPTATION_DAMAGE : feature
    FEATURE ||--o{ ADAPTATION_COST_BENEFIT_RESULT : feature
    HAZARD_SCENARIO ||--o{ ADAPTATION_DAMAGE : scenario
    HAZARD_SCENARIO ||--o{ ADAPTATION_COST_BENEFIT_RESULT : scenario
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
    ADAPTATION_COST_BENEFIT {
        bigint id
        bigint parameter_set_id PK
        bigint feature_id PK
        string hazard PK
        string adaptation_name PK
        float adaptation_protection_level PK
        float adaptation_cost
    }
    ADAPTATION_KIND {
        bigint id PK
        string name
        float standard_of_protection
        float damage_curve_scale_damage_fraction
        float damage_curve_shift_intensity
        float return_period_truncate
    }
    ADAPTATION_KIND_COST {
        bigint id PK
        bigint adaptation_kind_id FK
        float amount
        string units
        int recurrence_years
        int currency_year
    }
    ADAPTATION_INTERVENTION {
        bigint id PK
        bigint adaptation_kind_id FK
        geometry geometry
        float cost_npv
    }
    ADAPTATION_DAMAGE {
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
    ADAPTATION_COST_BENEFIT_RESULT {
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

Adaptation models are a draft addition. Existing `AdaptationCostBenefit` data and consumers remain in place; currency, cost-year defaults, and cross-epoch benefit aggregation still require design decisions.
