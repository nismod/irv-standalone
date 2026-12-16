"""Integration checks for the Jamaica ETL (requires ETL dependencies)."""
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.gis.geos import Point
from django.db import IntegrityError, connection, transaction
from django.db.migrations.exceptions import IrreversibleError
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from map.damage_quantiles import DAMAGE_PERCENTILES, DAMAGE_QUANTILE_FIELDS
from map.migration_test_utils import rewind_empty_damage_schema
from map.models import DamagesExpected, DamagesRp, Feature, FeatureLayer, HazardScenario
from map.test_hazard_scenario_migration import restore_schema_without_damage_fixtures

ETL_SCRIPTS = Path(__file__).resolve().parents[2] / 'etl' / 'scripts'
sys.path.insert(0, str(ETL_SCRIPTS))
HAS_ETL = all(importlib.util.find_spec(name) is not None for name in ('pyarrow', 'fiona', 'shapely'))


class ParquetFixture:
    def setUp(self):
        super().setUp()
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def parquet(self, name, data):
        import pyarrow as pa
        import pyarrow.parquet as pq
        path = Path(self.tmp.name) / name
        with path.open("wb") as output:
            pq.write_table(pa.table(data), output)
        return path


@skipUnless(HAS_ETL, 'requires pyarrow from the ETL environment')
class JamaicaETLTests(ParquetFixture, TestCase):
    def setUp(self):
        super().setUp()
        layer = FeatureLayer.objects.create(layer_name='roads', sector='transport', subsector='road', asset_type='edge')
        self.feature = Feature.objects.create(id=10, string_id='r1', layer=layer, properties={'asset_id': 'r1', 'asset_type': 'edge'}, geom=Point(1, 2, srid=4326))

    def test_expected_import_rerun_and_atomic_duplicate(self):
        from damages_exp_to_db import EXPECTED_VALUE_FIELDS, yield_expected_damages
        from result_import import import_results
        keys = ['scenario', 'feature']
        path = self.parquet('expected.parquet', {
            'uid': [10], 'hazard': ['fluvial'], 'rcp': ['4.5'], 'epoch': [2050],
            **{f'EAD_undefended_q{q}': [value] for q, value in zip(DAMAGE_PERCENTILES, (0, 2, 5, 8, 12))},
        })
        import_results(DamagesExpected, 'damages_expected', keys, EXPECTED_VALUE_FIELDS, yield_expected_damages(path))
        initial = DamagesExpected.objects.get()
        import_results(DamagesExpected, 'damages_expected', keys, EXPECTED_VALUE_FIELDS, yield_expected_damages(path))
        row = DamagesExpected.objects.get()
        self.assertEqual(row.id, initial.id)
        self.assertEqual(row.scenario.parameter_set.parameters, {'rcp': '4.5', 'epoch': 2050})
        self.assertEqual((row.damage_q05, row.damage_q50), (0, 5))
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            import_results(DamagesExpected, 'damages_expected', keys, EXPECTED_VALUE_FIELDS,
                           list(yield_expected_damages(path)) * 2)
        self.assertEqual(DamagesExpected.objects.count(), 1)

    def test_expected_import_reads_undefended_quantiles_and_separate_losses(self):
        from damages_exp_to_db import yield_expected_damages

        identifiers = {'uid': [10], 'hazard': ['fluvial'], 'rcp': ['4.5'], 'epoch': [2050]}
        both = self.parquet('both.parquet', {
            **identifiers, 'protection_standard': [100],
            'EAD_undefended_mean': [7.0], 'EAD_defended_mean': [2.0],
            'EAEL_undefended_mean': [0.75],
            **{f'EAD_undefended_q{q}': [3.0] for q in DAMAGE_PERCENTILES},
            **{f'EAD_defended_q{q}': [1.0] for q in DAMAGE_PERCENTILES},
        })
        rows = list(yield_expected_damages(both))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1]['damage_q50'], 3.0)
        self.assertEqual(rows[0][1]['eael_mean'], 0.75)
        defended = self.parquet('defended.parquet', {**identifiers, 'EAD_defended_mean': [2.0]})
        with self.assertRaisesRegex(ValueError, 'Missing expected damage columns'):
            list(yield_expected_damages(defended))

    def test_expected_quantile_validation(self):
        from damages_exp_to_db import yield_expected_damages

        columns = {'uid': [10], 'hazard': ['fluvial'], 'rcp': ['4.5'], 'epoch': [2050]}
        for flag, values, error in (
            (False, (None,) * 5, None),
            (True, (None,) * 5, 'Supply five quantiles'),
            (True, (0, 1, None, 3, 4), 'Supply five quantiles'),
            (True, (0, 2, 1, 3, 4), 'nondecreasing'),
            (True, (0, 1, 2, 3, float('nan')), 'finite'),
            (True, (-1, 1, 2, 3, 4), 'nonnegative'),
            (False, (0,) * 5, 'Supply five quantiles'),
        ):
            with self.subTest(flag=flag, values=values):
                path = self.parquet('validation.parquet', {
                    **columns, 'EAD_undefended_estimated': [flag],
                    **{f'EAD_undefended_q{q}': [value] for q, value in zip(DAMAGE_PERCENTILES, values)},
                })
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        list(yield_expected_damages(path))
                else:
                    _, row = next(yield_expected_damages(path))
                    self.assertTrue(all(row[field] is None for field in DAMAGE_QUANTILE_FIELDS))

    def test_duplicate_after_first_batch_rolls_back_results_and_parameters(self):
        from damages_rp_to_db import RP_VALUE_FIELDS
        from map.models import ModelParameterSet
        from result_import import import_results

        keys = ['scenario', 'feature', 'rp']
        params = {'rcp': '8.5', 'epoch': 2080}

        def rows():
            for rp in range(1001):
                yield params, {'feature_id': 10, 'hazard': 'fluvial', 'rp': rp}
            yield params, {'feature_id': 10, 'hazard': 'fluvial', 'rp': 0}

        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            import_results(DamagesRp, 'damages_rp', keys, RP_VALUE_FIELDS, rows())
        self.assertFalse(DamagesRp.objects.exists())
        self.assertFalse(ModelParameterSet.objects.filter(model_type='damages_rp').exists())

    def test_return_period_outer_join_and_uid_validation(self):
        from damages_rp_to_db import RP_VALUE_FIELDS, yield_return_period_damages
        from result_import import import_results
        column = 'fluvial__rp_100__rcp_4.5__epoch_2050__conf_None'
        exposure = self.parquet('exposure.parquet', {'uid': [10], column: [5.]})
        damage = self.parquet('damage.parquet', {
            'uid': [10], **{f'{column}_q{q}': [0.] for q in DAMAGE_PERCENTILES},
        })
        loss = self.parquet('loss.parquet', {'uid': [10], column + '_mean': [3.]})
        keys = ['scenario', 'feature', 'rp']
        import_results(DamagesRp, 'damages_rp', keys, RP_VALUE_FIELDS, yield_return_period_damages(exposure, damage, loss))
        row = DamagesRp.objects.get()
        self.assertEqual((row.damage_q50, row.loss_mean), (0, 3))
        other = self.parquet('other.parquet', {'uid': [99], column: [2.]})
        with self.assertRaisesRegex(ValueError, 'different UID order'):
            list(yield_return_period_damages(other, damage, loss))

    @skipUnless(False, "legacy avoided-damage adaptation ETL is retired")
    def test_adaptation_upsert_rejects_changed_protector(self):
        from adaptation_to_db import parse_adaptation, yield_adaptation
        from result_import import import_results
        import pandas as pd
        Feature.objects.create(id=11, string_id='p1', layer=self.feature.layer,
                               properties={}, geom=Point(2, 3, srid=4326))
        data = pd.DataFrame([{'uid': 10, 'adaptation_option': 'raise',
                              'flood_depth_protection_level': 1.0, 'adapt_cost_npv': 3.0,
                              'fluvial__rcp_4.5__avoided_EAD_mean': 9.0}])
        rows = list(yield_adaptation(parse_adaptation(data)))
        keys = ['parameter_set', 'feature', 'hazard', 'adaptation_name', 'adaptation_protection_level']
        fields = ['protector_feature_id', 'adaptation_cost', 'avoided_ead_amin', 'avoided_ead_mean', 'avoided_ead_amax', 'avoided_eael_amin', 'avoided_eael_mean', 'avoided_eael_amax']
        import_results(AdaptationCostBenefit, 'adaptation', keys, fields, rows)
        self.assertEqual(AdaptationCostBenefit.objects.get().protector_feature_id, 10)
        params, values = rows[0]
        values = {**values, 'protector_feature_id': 11}
        with self.assertRaisesRegex(ValueError, 'Conflicting protector'):
            import_results(AdaptationCostBenefit, 'adaptation', keys, fields, [(params, values)])
        self.assertEqual(AdaptationCostBenefit.objects.get().protector_feature_id, 10)

    @skipUnless(False, "legacy avoided-damage adaptation ETL is retired")
    def test_coastal_adaptation_preserves_mapped_protector(self):
        from coastal_adaptation_to_db import match_asset_to_protector, parse_adaptation, yield_adaptation
        from result_import import import_results
        import pandas as pd
        Feature.objects.create(id=11, string_id='p1', layer=self.feature.layer,
                               properties={}, geom=Point(2, 3, srid=4326))
        mappings = pd.DataFrame({'flood_id': ['p1']}, index=['r1'])
        protectors = pd.DataFrame({'uid': [11]}, index=['p1'])
        self.assertEqual(list(match_asset_to_protector(['r1'], protectors, mappings)), [11])
        data = pd.DataFrame([{'uid': 10, 'protector_feature_id': 11,
                              'adaptation_option': 'protect', 'adapt_cost_npv': 3.0,
                              'coastal__rcp_4.5__avoided_EAD_mean': 9.0}])
        keys = ['parameter_set', 'feature', 'hazard', 'adaptation_name', 'adaptation_protection_level']
        fields = ['protector_feature_id', 'adaptation_cost', 'avoided_ead_amin', 'avoided_ead_mean', 'avoided_ead_amax', 'avoided_eael_amin', 'avoided_eael_mean', 'avoided_eael_amax']
        import_results(AdaptationCostBenefit, 'adaptation', keys, fields, yield_adaptation(parse_adaptation(data)))
        result = AdaptationCostBenefit.objects.get()
        self.assertEqual((result.protector_feature_id, result.hazard, result.adaptation_protection_level), (11, 'flooding', 100))

    def test_feature_reload_preserves_results_and_rolls_back_unsafe_removal(self):
        from networks_to_db import reload_features
        scenario = HazardScenario.for_values('fluvial', 'damages_expected', {'rcp': '4.5', 'epoch': 2050})
        DamagesExpected.objects.create(feature=self.feature, scenario=scenario,
                                       **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 5))
        replacement = Feature(id=10, string_id='updated', layer_id='roads', properties={}, geom=Point(3, 4, srid=4326))
        reload_features([replacement], ['roads'])
        self.assertEqual(DamagesExpected.objects.get().damage_q50, 5)
        other = Feature(id=12, string_id='new', layer_id='roads', properties={}, geom=Point(1, 2, srid=4326))
        with self.assertRaisesRegex(ValueError, 'referenced by results'):
            reload_features([other], ['roads'])
        self.assertFalse(Feature.objects.filter(pk=12).exists())
        self.assertEqual(Feature.objects.get(pk=10).string_id, 'updated')

    @skipUnless(False, "legacy avoided-damage adaptation ETL is retired")
    def test_coastal_script_entrypoints_use_their_named_network_input(self):
        import runpy
        from types import SimpleNamespace
        import pandas as pd

        Feature.objects.create(id=11, string_id='p1', layer=self.feature.layer,
                               properties={}, geom=Point(2, 3, srid=4326))
        directory = Path(self.tmp.name)
        regular = directory / 'regular.csv'
        areal = directory / 'areal.csv'
        pd.DataFrame([{'damage_ref': 'asset', 'asset_id_column': 'asset_id'}]).to_csv(regular, index=False)
        pd.DataFrame([{'damage_ref': 'protection', 'asset_id_column': 'id'}]).to_csv(areal, index=False)
        risk = directory / 'risk.csv'
        pd.DataFrame([{'id': 'p1', 'adaptation_option': 'raise',
                       'flood_depth_protection_level': 1.0, 'adapt_cost_npv': 3.0,
                       'coastal__rcp_4.5__avoided_EAD_mean': 9.0}]).to_csv(risk, index=False)
        uid = self.parquet('area_uid.parquet', {'id': ['p1'], 'uid': [11]})
        output = directory / 'area.txt'
        workflow = SimpleNamespace(
            input=SimpleNamespace(avoided_risk=risk, uid=uid, network_layers=areal),
            wildcards=SimpleNamespace(layer='protection'), output=output,
            config={'network_layers': regular},
        )
        runpy.run_path(str(ETL_SCRIPTS / 'adaptation_to_db.py'), run_name='__main__', init_globals={'snakemake': workflow})
        self.assertTrue(output.exists())
        self.assertEqual(AdaptationCostBenefit.objects.get(feature_id=11).protector_feature_id, 11)

        pd.DataFrame([{'asset_id': 'r1', 'adaptation_option': 'protect', 'adapt_cost_npv': 3.0,
                       'coastal__rcp_4.5__avoided_EAD_mean': 9.0}]).to_csv(risk, index=False)
        uid = self.parquet('asset_uid.parquet', {'asset_id': ['r1'], 'uid': [10]})
        protector_uid = self.parquet('protector_uid.parquet', {'id': ['p1'], 'uid': [11]})
        mappings = self.parquet('mappings.parquet', {'asset_id': ['r1'], 'flood_id': ['p1']})
        output = directory / 'asset.txt'
        workflow = SimpleNamespace(
            input=SimpleNamespace(avoided_risk=risk, uid=uid, p_uid=protector_uid,
                                  protector_dict=mappings, network_layers=regular),
            wildcards=SimpleNamespace(layer='asset'), output=output,
            config={'network_layers': areal},
        )
        runpy.run_path(str(ETL_SCRIPTS / 'coastal_adaptation_to_db.py'), run_name='__main__', init_globals={'snakemake': workflow})
        self.assertTrue(output.exists())
        self.assertEqual(AdaptationCostBenefit.objects.get(feature_id=10).protector_feature_id, 11)

    def test_feature_reload_rejects_layer_changes_and_out_of_scope_layers(self):
        from networks_to_db import reload_features
        FeatureLayer.objects.create(layer_name='roads_b', sector='transport', subsector='road', asset_type='edge')
        FeatureLayer.objects.create(layer_name='other', sector='transport', subsector='road', asset_type='edge')
        moved = Feature(id=10, string_id='changed', layer_id='roads_b', properties={}, geom=Point(3, 4, srid=4326))
        new_feature = Feature(id=12, string_id='new', layer_id='roads', properties={}, geom=Point(1, 2, srid=4326))
        with self.assertRaisesRegex(ValueError, 'already belongs to roads'):
            reload_features([new_feature, moved], ['roads', 'roads_b'])
        self.assertFalse(Feature.objects.filter(pk=12).exists())
        self.feature.refresh_from_db()
        self.assertEqual((self.feature.layer_id, self.feature.string_id), ('roads', 'r1'))
        outside = Feature(id=20, string_id='new', layer_id='other', properties={}, geom=Point(1, 2, srid=4326))
        with self.assertRaisesRegex(ValueError, 'outside this source'):
            reload_features([outside], ['roads', 'roads_b'])
        self.assertFalse(Feature.objects.filter(pk=20).exists())

    def test_export_has_database_uid_and_no_embedded_scenarios(self):
        from db_to_geojsonseq import feature_as_geojson
        result = feature_as_geojson(self.feature)
        self.assertEqual(result['id'], 10)
        self.assertEqual(result['properties']['uid'], 10)
        self.assertEqual(result['geometry']['type'], 'Point')


@skipUnless(HAS_ETL, 'requires pyarrow from the ETL environment')
class DamageQuantileCutoverTests(ParquetFixture, TransactionTestCase):
    def migrate(self, name):
        target = [("map", name)]
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def test_cutover_requires_backfill_and_preserves_result_identity(self):
        from backfill_damage_quantiles import main

        self.addCleanup(restore_schema_without_damage_fixtures)
        target = [("map", "0040_repair_large_parameter_keys")]
        executor = MigrationExecutor(connection)
        rewind_empty_damage_schema(executor, target)
        legacy = executor.loader.project_state(target).apps
        layer = FeatureLayer.objects.create(layer_name="roads", sector="transport", subsector="road", asset_type="edge")
        feature = Feature.objects.create(layer=layer, string_id="road", properties={}, geom=Point(1, 2, srid=4326))
        parameters = {"rcp": "4.5", "epoch": 2050}
        expected_scenario = HazardScenario.for_values("fluvial", "damages_expected", parameters)
        rp_scenario = HazardScenario.for_values("fluvial", "damages_rp", parameters)
        other_scenario = HazardScenario.for_values("coastal", "damages_rp", {"GWL": 2, "SLR": 0.5})
        expected = legacy.get_model("map", "DamagesExpected").objects.create(
            feature_id=feature.id, scenario_id=expected_scenario.id, ead_mean=25, eael_mean=9,
        )
        period = legacy.get_model("map", "DamagesRp").objects.create(
            feature_id=feature.id, scenario_id=rp_scenario.id, rp=100, loss_mean=8,
        )
        legacy.get_model("map", "DamagesRp").objects.create(
            feature_id=feature.id, scenario_id=other_scenario.id, rp=50,
        )
        expanded = self.migrate("0041_add_damage_quantiles")
        with self.assertRaisesMessage(RuntimeError, "Damage quantile backfill is incomplete"):
            self.migrate("0042_require_damage_quantiles")

        expected_path = self.parquet("expected-backfill.parquet", {
            "uid": [feature.id, feature.id + 100],
            "hazard": ["fluvial", "fluvial"], "rcp": ["4.5", "4.5"], "epoch": [2050, 2050],
            **{f"EAD_undefended_q{q}": [value, value] for q, value in zip(DAMAGE_PERCENTILES, (0, 3, 5, 7, 9))},
        })
        prefix = "fluvial__rp_100__rcp_4.5__epoch_2050__conf_None"
        rp_path = self.parquet("rp-backfill.parquet", {
            "uid": [feature.id], f"{prefix}_estimated": [False],
            **{f"{prefix}_q{q}": [None] for q in DAMAGE_PERCENTILES},
        })
        normalized = self.parquet("normalized.parquet", {
            "uid": [feature.id], "hazard": ["coastal"], "parameters": ['{"SLR":0.5,"GWL":2.0}'], "rp": [50],
            **{field: [value] for field, value in zip(DAMAGE_QUANTILE_FIELDS, (1, 2, 3, 4, 5))},
        })

        with patch.object(sys, "argv", ["backfill", "--expected", str(expected_path)]):
            main()
        with self.assertRaisesMessage(RuntimeError, "damages_rp: 2 rows"):
            self.migrate("0042_require_damage_quantiles")
        self.assertTrue(expanded.get_model("map", "DamagesExpected").objects.get(id=expected.id).quantiles_loaded)

        args = [
            "backfill", "--expected", str(expected_path), "--return-period", str(rp_path),
            "--return-period", str(normalized),
        ]
        progress = StringIO()
        with (
            patch.object(sys, "argv", args),
            patch("backfill_damage_quantiles.PROGRESS_INTERVAL", 1),
            redirect_stdout(progress),
        ):
            main()
            main()
        self.assertIn(f"staged rows from {normalized} (1 so far)", progress.getvalue())
        self.assertIn("damages_rp: updating matched results", progress.getvalue())
        self.assertIn("Damage quantile backfill committed", progress.getvalue())
        previous = self.migrate("0042_require_damage_quantiles")
        with self.assertRaisesMessage(IrreversibleError, "map.0042_require_damage_quantiles"):
            self.migrate("0041_add_damage_quantiles")
        self.assertEqual(previous.get_model("map", "DamagesExpected").objects.get(id=expected.id).mean_damage_for_aggregation, 25)
        self.migrate("0043_remove_damage_aggregation_mean")
        with self.assertRaisesMessage(IrreversibleError, "map.0043_remove_damage_aggregation_mean"):
            self.migrate("0042_require_damage_quantiles")
        with connection.cursor() as cursor:
            columns = connection.introspection.get_table_description(cursor, "damages_expected")
            self.assertNotIn("mean_damage_for_aggregation", {column.name for column in columns})
        stored_expected = DamagesExpected.objects.get(id=expected.id)
        stored_period = DamagesRp.objects.get(id=period.id)
        self.assertEqual(stored_expected.pk, (expected_scenario.id, feature.id))
        self.assertEqual(stored_period.pk, (rp_scenario.id, feature.id, 100))
        self.assertEqual(stored_expected.eael_mean, 9)
        self.assertEqual((stored_expected.damage_q05, stored_expected.damage_q50, stored_expected.damage_q95), (0, 5, 9))
        self.assertEqual(stored_period.loss_mean, 8)
        self.assertTrue(all(getattr(stored_period, field) is None for field in DAMAGE_QUANTILE_FIELDS))
        self.assertEqual(DamagesRp.objects.get(scenario=other_scenario).damage_q50, 3)
        for invalid in (None, -1, float("nan"), float("inf")):
            with self.subTest(invalid=invalid):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    DamagesExpected.objects.filter(id=expected.id).update(damage_q95=invalid)
