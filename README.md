# Infrastructure Risk Visualisation Tool

This project provides interactive data visualisations of risk analysis results.

The tool presents the infrastructure systems and hazards considered in the
analysis, then presents results as modelled for the whole system at a fine
scale.

Other functionality:

- Zoom in to see networks in detail.
- See an overview of hazard data.
- Inspect details of hazard layers.
- Query attributes of elements of the system.
- Range of potential economic impacts of failure, consisting of direct damages
  to infrastructure assets and indirect economic losses resulting from
  infrastructure service disruption (loss of power, loss of access).
- Explore a cost-benefit analysis of adaptation measures.

This README covers requirements and steps through how to prepare data for
visualisation and how to run the tool.

Architectural decisions are recorded
in [Architecture Decision Records](adr/README.md).

1. Data preparation
2. Build and run
3. Deployment

## Data preparation

The visualisation tool runs using prepared versions of analysis data and results:

- Rasters stored as Cloud-Optimised GeoTIFFs, with metadata ingested into
  Terracotta databases by a Django management command
- Zarr raster stacks for pixel queries, prepared by a Django management command
- Vector (asset or feature) data stored in a PostgreSQL database
- Vector data preprocessed into Mapbox Vector Tiles

See `./etl` directory for details.

## Build and run

Running the application requires the vector tileserver, the Django backend,
the PostgreSQL database, and the app frontend. Django serves raster tiles and
pixel data using the prepared raster metadata and stacks.

To run all of these through docker compose on a local machine, run:

```bash
docker compose -f docker-compose.dev.yml up
```

The following sections describe the dependencies and dev setup for each service.


### Node and npm

The build and run steps use [node.js](https://nodejs.org/) - this provides the
`npm` command.

Install required packages. Run from the `frontend` directory:

```bash
npm install
```

### Run the backend Django app

Run `docker compose` to run the Django app, Postgres database, vector tileserver,
and frontend in containers (behind a Traefik proxy.) The Django app runs in
development mode, picking up any local changes that you make to the code in the
`irvapp/` directory.

```bash
docker compose -f docker-compose.dev.yml up -d
```

Run the Django database migrations inside the `django` container, to create the backend database tables (or apply any database changes since you last ran the app):

```bash
docker compose -f docker-compose.dev.yml exec django python manage.py migrate
```

If this is your first time running the Django app, you'll need to create an admin user.

```bash
docker compose -f docker-compose.dev.yml exec django python manage.py createsuperuser
```

### Map configuration

With the app running and migrations applied, sign in to
[Django admin](http://localhost/admin/) using the admin account created above.

Use **Map configs** to set up the initial base map view when configuring the app
for the first time. Set `latitude` and `longitude` to the centre of your study
area and `zoom` to the starting zoom level. Adjust `minZoom`, `maxZoom`,
`minPitch`, and `maxPitch` to control the permitted view range. These entries
use the **Number** type. Migrations seed defaults for Jamaica; update them for
your study area, then reload the app.

#### App currency

Edit the `currency` entry under **Map configs**. Set its type to **String** and
its value to a three-letter ISO currency code, such as `MUR`, `GBP`, or `USD`,
then reload the app. The default is `JMD`.

The frontend exposes this as `mapViewConfig.app.currency`. Asset damage and
adaptation field specs carry a display `unit`, such as `MUR` or `MUR/day`, which
their legend, tooltip, and list formatters use. Damage chart and table headings
use the configured currency's symbol, retaining `J$` for `JMD`. Number formatting
follows the browser locale.
The data must already be expressed in that currency; this setting does not
convert values. Raster financial layers retain their dataset-specific units.

### Populating the database

#### Infrastructure tree and layers

Migration 0026 links infrastructure tree leaves whose node IDs match feature
layer names and warns about unmatched leaves. Review warnings after loading
layers, then link remaining leaves in Django admin. After loading feature
layers, run `python manage.py link_feature_layers`; assign any remaining layers
to datasets in admin. See [ADR 0001](adr/0001-layer-identities-and-datasets.md)
for layer identity, access, and ordering decisions.

Migration 0027 creates raster layers for existing datasets with tile sources.
Review the generated layers and move them to shared datasets as needed. Assign
datasets on layer identities and configure labels, units, colours, and display
order on raster layers in Django admin. See [ADR 0002](adr/0002-raster-layer-access.md)
for raster access rules.

Model scenarios are discovered from result rows via
`GET /api/map/model-scenarios/{field_group}` (`damages_expected` or `adaptation`).
It accepts layer and asset filters, an optional hazard, and for adaptation an
optional `protector_id`. See [ADR 0009](adr/0009-single-hazard-damage-scenarios.md)
for damage scenario selection and hazard scoping.

Migration `map.0037` backfills hazard scenarios for existing damage rows and
builds their new keys. Pause app and ETL writers during the upgrade. For a
development database with confirmed disposable damage fixtures, save the seed
options and run `TRUNCATE damages_expected, damages_rp CONTINUE IDENTITY`
before migrating. After the upgrade, rerun the seed with those options and a
fresh run name. Omit `--replace` so existing adaptation results and their run
ownership are preserved. See [ADR 0005](adr/0005-domain-layers-and-hazard-scenarios.md)
for the domain layer and hazard scenario decisions.

Migration `map.0038` keeps the undefended expected-damage row and its ID for
each asset and scenario. It stops if an asset and scenario have defended
results but lack an undefended result. Back up expected damage before the
upgrade to retain the defended variants. Apply the migration while the app
and ETL writers are paused, then release the matching backend and frontend.
See [ADR 0006](adr/0006-undefended-expected-damage.md) for the decision.

Expected-damage requests reject `protection_standard` as a top-level result
dimension, including the value `0`. Models that vary by protection standard
can include it in `parameters`, like `epoch` or `rcp`. See
[ADR 0007](adr/0007-protection-standard-model-parameter.md).

Migration `map.0039` stores each parameter set as a JSONB object. Back up the
database, pause the app and ETL jobs, then migrate with the new backend. The
migration corrects keys affected by the old large-float conversion and stops
on other mismatches or on conflicting keys. Use the reported IDs to resolve
the discrepancies before retrying. Check scenario discovery and result lookup
before resuming traffic and imports. To roll back, keep the app and ETL jobs
paused, run `python manage.py migrate map 0038`
with the new backend to restore the parameter rows, then restart the previous
backend. See [ADR 0008](adr/0008-model-parameter-sets-as-jsonb.md) for the decision.

Migration `map.0040` applies the same key repair to databases that already
ran the original JSONB migration.

For an existing damage database awaiting the quantile backfill, rehearse
migrations `map.0041` through `map.0043` on staging with the Parquet files
described in the [ETL guide](etl/README.md#jamaica-database-import).
Pause app and ETL writers and take a database backup before cutover. From
`etl` with the ETL environment configured for the target database, run:

```sh
python ../irvapp/manage.py migrate map 0041
python scripts/backfill_damage_quantiles.py --expected /path/to/expected.parquet --return-period /path/to/damages.parquet
python ../irvapp/manage.py migrate
```

Repeat each argument for additional files. The backfill shows progress as it
reads and matches results, reports unmatched input and uncovered results, and
can be rerun. Migration `map.0042` requires complete coverage. Migration
`map.0043` removes the expected-damage mean used for hazard totals. Databases
that already applied `map.0042` can apply `map.0043` directly. Verify matched
results on staging, then release the matching backend and frontend.

Migrations `map.0042` and `map.0043` are irreversible. Rehearse rollback on
staging by restoring the pre-cutover database backup and verifying damage
results with the previous backend and frontend. For a production rollback,
pause app and ETL writers, restore that backup, then restart the previous
release. Reconcile any writes made after the backup before resuming traffic.

Damage responses expose five `damage_q*` fields for direct damages. The
attribute and ranking endpoints require the selected hazard code and its
scenario parameters. Maps and rankings show one hazard at a time. See
[ADR 0010](adr/0010-damage-quantiles.md) for the quantile data model.
Deployments using a custom risk provider need to supply the same response and
query contract for the shared frontend.

The first time that you run the Django app, the backend database will be empty.
The next step runs `pg_restore` to load data to the database from a backup.
This runs `pg_restore` on the host against the database running in
docker, which is available through `postgresql-client` packages
([various routes to download](https://www.postgresql.org/download/)) or through
[conda-forge](https://anaconda.org/channels/conda-forge/packages/postgresql/overview).

```
PGPORT=5432 \
PGHOST=localhost \
PGUSER=docker \
PGPASSWORD=docker \
PGDATABASE=jamaicadev \
pg_restore -cC -j 8 -d jamaicadev ./archive/jamaicadev_2023-05-16.dump
```

#### Raster and pixel data

Django serves raster tiles using the Terracotta Python library. Configure
`RasterTileSource` records in Django admin with a `path_template` for the raster
files and a `database` for their metadata (default: `terracotta.sqlite`). Link
the sources to raster layers as described above.

After applying migrations and loading or configuring those records, ingest the
prepared rasters with the Django management command. From the project root:

```bash
docker compose -f docker-compose.dev.yml run --rm \
  --volume ./tileserver/raster/data:/data/raster:rw \
  django python manage.py ingest_rasters /data/raster
```

The command reads each source's `path_template` and `database` from the Django
database. Relative paths are resolved against the supplied base directory,
which defaults to `RASTER_BASE_PATH` or `/data/raster`. The volume override
allows ingestion to write metadata; the running Django service mounts the same
directory read-only and uses `TILEDB_URI=/data/raster` to find metadata databases.
Raster paths recorded during ingestion must also be accessible to that service.

Prepare the pixel stack data with the Django command below, using a local
Python environment with the backend requirements installed:

```bash
python irvapp/manage.py ingest_pixel_stacks \
  /path/to/jamaica-infrastructure/processed_data \
  tileserver/stacks
```

#### Synthetic development results

Once feature geometries and hazard rasters have been imported, the optional
`seed_synthetic_results` command creates **synthetic UI fixtures**, not risk
estimates. It samples existing features and reads complete climate scenarios
from each hazard's raster catalogue. Return period and confidence are excluded
from the model parameters; return-period damage rows use only periods actually
available for that scenario. No raster files or vector tiles are changed.

Apply migrations, then preview a small run:

```bash
docker compose -f docker-compose.dev.yml exec django python manage.py migrate
docker compose -f docker-compose.dev.yml exec django python manage.py seed_synthetic_results --layer road_edges_class_a --layer elec_edges_high --hazard fluvial --hazard pluvial --dry-run
```

Remove `--dry-run` to generate the results. By default the command samples up to
25 positive-ID features per layer using `--seed 42`. Repeat `--layer` or
`--hazard` to choose a scope, or omit them to use all feature layers and hazard
rasters. `--limit-per-layer` changes the sample size. The seed determines both
the sample and the values, independently of Python's process hash seed.

For every feature in the selected layers, use `--all-features` instead of
`--limit-per-layer`. This uses database-side generation and compact ownership
intervals to handle full networks without keeping every result ID in memory.
Each coverage mode is reproducible with the same seed and options.

To discard **all existing damage and adaptation results** before generation,
add `--replace`. This empties all four result tables and their synthetic run
records, including results outside the selected layers/hazards. It preserves
feature records and raster/dataset configuration. Preview with `--dry-run` first.
Replacement and generation run in one transaction: a failure restores the old
results. Large replacements hold locks on result tables until they commit.

The command creates undefended expected annual damage, return-period damage
and three visibly named synthetic adaptation options with positive costs.
Larger samples include zero and missing values. The first sampled feature in each layer acts as a
synthetic protector, including a self-protection result; the output lists its
ID. Full-network runs use one default protector per 100 features to keep
protected-feature responses manageable. Alternatively, repeat `--protector-id`
to use specified existing features.
Select a protector feature and switch to Protected Features to inspect its links.

Runs are named (`--name development` by default). Repeating the same ordinary
run is a no-op; `--replace` always regenerates. Without `--replace`, existing
result keys are skipped, never overwritten. New result IDs (or their exact
ownership intervals) are recorded transactionally in `synthetic_data_runs`, so
cleanup removes only that run's rows and any parameter sets it created that are
still unreferenced:

```bash
docker compose -f docker-compose.dev.yml exec django python manage.py seed_synthetic_results --name development --clear --dry-run
docker compose -f docker-compose.dev.yml exec django python manage.py seed_synthetic_results --name development --clear
```

Writes and cleanup require `DEBUG=True`; dry runs are read-only. The command
does not change dataset permissions. Each selected hazard exposes its own
parameters, such as GWL for river flooding or SLR for coastal flooding.
Legacy RCP/year map values embedded in vector
tiles are not replaced by this command, whereas bulk-API GWL/SLR values use the
generated rows. Feature geometry, tile feature IDs, and the selected country
must already agree for map values and asset-list locations to agree.

### Run the frontend app in development mode

Start the app server (from the `frontend`  directory):

```bash
npm start
```

This should automatically open a browser tab. If not, open:

    firefox http://localhost:5173/

See `./deploy` directory for details.

#### Numeric scenario controls

Scenario controls use selects by default. Set `numericControl="slider"` on
`ModelParameterControls`, `DamageSourceControl`, or `FieldSpecControl` to render
finite numeric options as sliders, including GWL and SLR.
Sliders stop only at available catalogue values and preserve valid scenario
combinations. Categorical values and numeric strings remain selects; controls
with a single available value are disabled.
The network-layer damage panel enables slider mode for its numeric parameters.
It also shows a disabled return-period control at the maximum available for the
matching hazard rasters. Hazards with different return periods have separate
controls. This describes the displayed hazard maps; damage values remain
expected annual estimates.


## Acknowledgements

This tool has been developed through several projects.

- [v0.1](https://github.com/oi-analytics/oi-risk-vis/releases/tag/v0.1-argentina)
  was developed by Oxford Infrastructure Analytics for the Government of
  Argentina with funding support from the World Bank Group and Global Facility
  for Disaster Reduction and Recovery (GFDRR).
- [v0.2](https://github.com/oi-analytics/oi-risk-vis/releases/tag/v0.2.0-seasia)
  was developed by Oxford Infrastructure Analytics for the Disaster Risk
  Financing and Insurance Program (DRFIP) of the World Bank with support from
  the Japan&mdash;World Bank Program for Mainstreaming DRM in Developing
  Countries, which is financed by the Government of Japan and managed by the
  Global Facility for Disaster Reduction and Recovery (GFDRR) through the Tokyo
  Disaster Risk Management Hub.
- [v0.3..v0.4](https://github.com/nismod/irv-jamaica/releases/tag/0.4.32)
  was developed by the Oxford Programme for Sustainable Infrastructure
  Systems in the Environmental Change Institute, University of Oxford, for the
  Government of Jamaica (GoJ) as part of a project funded by UK Aid (FCDO). The
  initiative formed part of the Coalition for Climate Resilient Investment’s
  (CCRI) collaboration with the GoJ, which also includes analysis of
  nature-based approaches to build resilience in Jamaica to be procured and
  funded by the Green Climate Fund (GCF). Subsequently the Climate Studies Group
  Mona at the University of the West Indies contributed to further development
  funded by UK International Development (FCDO).
- the current version is under development by the Oxford Programme for Sustainable
  Infrastructure Systems, University of Oxford, again funded by UK International
  Development (FCDO).
