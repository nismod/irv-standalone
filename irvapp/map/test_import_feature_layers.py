from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from map.models import Dataset, FeatureLayer, FeatureLayerStyle, InfrastructureTree, LayerIdentity


class ImportFeatureLayersTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "layers.csv"

    def import_rows(self, rows):
        self.path.write_text("layer,sector,subsector,asset_type\n" + rows)
        output = StringIO()
        call_command("import_feature_layers", str(self.path), stdout=output)
        return output.getvalue()

    def test_rerun_preserves_curated_metadata_and_reports_unassigned(self):
        dataset = Dataset.objects.create(id="data", label="Data", group="group")
        layer = FeatureLayer.objects.create(
            layer_name="roads", sector="curated", subsector="road", asset_type="edge",
            display_order=7, stacking_order=9,
        )
        LayerIdentity.objects.filter(pk="roads").update(dataset=dataset)
        rows = "roads,transport,road,edge\nrail,transport,rail,track\n"
        output = self.import_rows(rows)
        self.assertIn("Existing metadata differs", output)
        self.assertIn("rail", output)
        self.assertEqual(LayerIdentity.objects.get(pk="rail").kind, "feature")
        layer.refresh_from_db()
        self.assertEqual((layer.sector, layer.display_order, layer.stacking_order), ("curated", 7, 9))
        self.assertEqual(layer.identity.dataset, dataset)
        self.assertIn("Created 0", self.import_rows(rows))
        self.assertEqual(FeatureLayer.objects.count(), 2)

    def test_collision_rolls_back_all_layers(self):
        LayerIdentity.objects.create(id="raster", kind="raster")
        with self.assertRaisesMessage(CommandError, "belongs to raster"):
            self.import_rows("new,transport,road,edge\nraster,transport,road,edge\n")
        self.assertFalse(LayerIdentity.objects.filter(pk="new").exists())

    def test_conflicting_input_definitions_are_rejected(self):
        with self.assertRaisesMessage(CommandError, "conflicting definitions"):
            self.import_rows("roads,transport,road,edge\nroads,transport,road,node\n")
        self.assertFalse(FeatureLayer.objects.exists())

    def test_links_matching_styles_and_leaf_nodes_on_create_and_reuse(self):
        FeatureLayer.objects.create(layer_name="roads", sector="transport", subsector="road", asset_type="edge", display_order=7)
        root = InfrastructureTree.objects.create(node_id="transport", node_name="Transport")
        for layer_id in ("roads", "rail"):
            FeatureLayerStyle.objects.create(layer_id=layer_id, label=f"Curated {layer_id}", style_type="line", color="#123456")
            InfrastructureTree.objects.create(node_id=layer_id, node_name=layer_id.title(), parent=root)
        rows = "roads,transport,road,edge\nrail,transport,rail,track\n"
        output = self.import_rows(rows)
        self.assertIn("Linked 2 style(s) and 2 tree", output)
        for layer_id in ("roads", "rail"):
            style = FeatureLayerStyle.objects.get(pk=layer_id)
            node = InfrastructureTree.objects.get(pk=layer_id)
            self.assertEqual(style.feature_layer_id, layer_id)
            self.assertEqual(style.label, f"Curated {layer_id}")
            self.assertEqual(node.feature_layer_id, layer_id)
            self.assertEqual(node.parent_id, root.pk)
        self.assertEqual(FeatureLayer.objects.get(pk="roads").display_order, 7)
        self.assertIn("Linked 0 style(s) and 0 tree", self.import_rows(rows))

    def test_reports_tree_conflicts_without_overwriting_curated_links(self):
        roads = FeatureLayer.objects.create(layer_name="roads", sector="transport", subsector="road", asset_type="edge")
        other = FeatureLayer.objects.create(layer_name="other", sector="transport", subsector="road", asset_type="edge")
        InfrastructureTree.objects.create(node_id="curated", node_name="Curated", feature_layer=roads)
        InfrastructureTree.objects.create(node_id="roads", node_name="Roads")
        InfrastructureTree.objects.create(node_id="rail", node_name="Rail")
        InfrastructureTree.objects.create(node_id="rail-child", node_name="Rail child", parent_id="rail")
        InfrastructureTree.objects.create(node_id="port", node_name="Port", feature_layer=other)
        output = self.import_rows("roads,transport,road,edge\nrail,transport,rail,track\nport,transport,port,port\n")
        self.assertIn("layer already linked to 'curated'", output)
        self.assertIn("tree node 'rail': has children", output)
        self.assertIn("tree node 'port': already linked to 'other'", output)
        self.assertIsNone(InfrastructureTree.objects.get(pk="roads").feature_layer_id)
        self.assertIsNone(InfrastructureTree.objects.get(pk="rail").feature_layer_id)
        self.assertEqual(InfrastructureTree.objects.get(pk="port").feature_layer_id, "other")
        self.assertEqual(InfrastructureTree.objects.get(pk="curated").feature_layer_id, "roads")
