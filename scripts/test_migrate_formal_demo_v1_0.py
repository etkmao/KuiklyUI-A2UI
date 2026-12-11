import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from migrate_formal_demo_v1_0 import SOURCE, TARGET, migrate_document, migrate_messages, markdown_heading
from validate_v1_0_catalogs import CATALOGS_DIR, CUSTOM_COMPONENTS, CUSTOM_FUNCTIONS, SPEC_ROOT, build_catalog, materialize_catalogs, read_json, validate_references


class FormalDemoMigrationTest(unittest.TestCase):
    def test_all_formal_assets_are_current_and_preserve_original_stream_order(self):
        count = 0
        for directory in ("a2ui_components", "a2ui_custom_components", "a2ui_custom_functions"):
            for source in (SOURCE / directory).rglob("*.json"):
                with self.subTest(path=source):
                    old = json.loads(source.read_text())
                    original = copy.deepcopy(old)
                    new = migrate_document(old)
                    self.assertEqual(original, old)
                    self.assertEqual(new, json.loads((TARGET / source.relative_to(SOURCE)).read_text()))
                    self.assertEqual(len(old["messages"]), len(new["messages"]))
                    for before, after in zip(old["messages"], new["messages"]):
                        branch = next(key for key in before if key != "version")
                        self.assertEqual(set(before), set(after))
                        self.assertEqual(before[branch]["surfaceId"], after[branch]["surfaceId"])
                        self.assertEqual("1.0", after["version"])
                    count += 1
        self.assertEqual(108, count)

    def test_dynamic_date_heading_keeps_its_bound_expression(self):
        self.assertEqual({"@call": "formatString", "args": {"value": "## ${formatDate(value:${/date}, format:'MMM d, yyyy')}"}},
                         markdown_heading({"@call": "formatDate", "args": {"value": {"@path": "/date"}, "format": "MMM d, yyyy"}}, 2))

    def test_children_collection_path_and_business_data_are_not_rewritten(self):
        stream = [{"version": "v0.9", "createSurface": {"surfaceId": "example"}},
                  {"version": "v0.9", "updateComponents": {"surfaceId": "example", "components": [
                      {"id": "root", "component": "List", "children": {"componentId": "item-text", "path": "/items"}},
                      {"id": "item-text", "component": "Text", "text": {"path": "name"}}]}},
                  {"version": "v0.9", "updateDataModel": {"surfaceId": "example", "value": {"items": [{"path": "literal", "name": "item-text", "call": "literal"}]}}}]
        new = migrate_messages(stream)
        self.assertEqual({"componentId": "item_text", "path": "/items"}, new[1]["updateComponents"]["components"][0]["children"])
        self.assertEqual(stream[-1]["updateDataModel"], new[-1]["updateDataModel"])

    def test_bool_custom_function_is_not_misdeclared_as_validation_result(self):
        source = SOURCE / "a2ui_custom_functions/02_boolean_return/1_custom_is_vip.json"
        new = migrate_document(json.loads(source.read_text()))
        components = new["messages"][1]["updateComponents"]["components"]
        button = next(component for component in components if component["id"] == "vip_btn")
        self.assertEqual("numeric", button["@checks"][0]["condition"]["@call"])
        self.assertEqual(3, button["@checks"][0]["condition"]["args"]["min"])
        info = next(component for component in components if component["id"] == "info")
        self.assertEqual("isVip", info["text"]["@call"])
        self.assertEqual("custom_functions_catalog_v1_0.json", info["text"]["catalogId"])

    def test_custom_catalogs_are_explicit_leaf_overrides(self):
        stream = [{"version": "v0.9", "createSurface": {"surfaceId": "test", "catalogId": "custom_components_catalog.json"}},
                  {"version": "v0.9", "updateComponents": {"surfaceId": "test", "components": [
                      {"id": "root", "component": "Column", "children": ["custom", "greeting"]},
                      {"id": "custom", "component": "MyA2UIView", "text": "Custom"},
                      {"id": "greeting", "component": "Text", "variant": "h3", "text": {"call": "getGreeting", "args": {"name": {"path": "/name"}}}}]}}]
        new = migrate_messages(stream)
        self.assertEqual("https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json", new[0]["createSurface"]["catalogId"])
        components = new[1]["updateComponents"]["components"]
        self.assertNotIn("@catalogId", components[0])
        self.assertEqual("custom_components_catalog_v1_0.json", components[1]["@catalogId"])
        self.assertEqual({"@call": "getGreeting", "catalogId": "custom_functions_catalog_v1_0.json", "args": {"name": {"@path": "/name"}}}, components[2]["text"])
        self.assertNotIn("variant", components[2])

    def test_id_collisions_are_rejected(self):
        stream = [{"version": "v0.9", "updateComponents": {"surfaceId": "test", "components": [
            {"id": "item-text", "component": "Text", "text": "A"}, {"id": "item_text", "component": "Text", "text": "B"}]}}]
        with self.assertRaisesRegex(ValueError, "collision"):
            migrate_messages(stream)

    def test_custom_styles_are_kept_and_use_an_explicit_extension_catalog(self):
        stream = [{"version": "v0.9", "createSurface": {"surfaceId": "test"}},
                  {"version": "v0.9", "updateComponents": {"surfaceId": "test", "components": [
                      {"id": "root", "component": "Text", "text": "A", "styles": {"fontSize": 24, "textColor": "basic_text_primary"}}]}}]
        new = migrate_messages(stream)
        self.assertEqual("kuikly_a2ui_catalog_v1_0.json", new[0]["createSurface"]["catalogId"])
        self.assertEqual(stream[1]["updateComponents"]["components"][0]["styles"], new[1]["updateComponents"]["components"][0]["styles"])

    def test_concrete_colors_and_legacy_style_shorthand_cannot_be_generated(self):
        for styles in ({"color": "#123456"}, {"backgroundColor": "rgba(0, 0, 0, 0.1)"},
                       {"color": 16777215}, {"boxShadow": "0 2 8 card_shadow"},
                       {"backgroundLinearGradient": "to-right brand_primary basic_function_blue"},
                       {"border": "1 solid #123456"}):
            with self.subTest(styles=styles), self.assertRaisesRegex(ValueError, "explicit migration|string or binding"):
                migrate_messages([{"version": "v0.9", "createSurface": {"surfaceId": "token-test"}},
                                  {"version": "v0.9", "updateComponents": {"surfaceId": "token-test", "components": [
                                      {"id": "root", "component": "Text", "text": "Color values require review", "styles": styles}]}}])

    def test_token_bindings_gradient_shadow_and_border_preserve_layout(self):
        styles = {"color": {"path": "/titleColor"}, "padding": 12,
                  "backgroundLinearGradient": {"direction": "to-right", "colorStops": [
                      {"color": "brand_primary", "stop": 0}, {"color": "basic_function_blue", "stop": 1}]},
                  "boxShadow": {"offsetX": 0, "offsetY": 2, "radius": 8, "color": "card_shadow"},
                  "border": "1 solid card_border"}
        result = migrate_messages([{"version": "v0.9", "createSurface": {"surfaceId": "token-test"}},
                                   {"version": "v0.9", "updateComponents": {"surfaceId": "token-test", "components": [
                                       {"id": "root", "component": "Text", "text": "Tokens", "styles": styles}]}}])
        generated = result[1]["updateComponents"]["components"][0]["styles"]
        self.assertEqual({"@path": "/titleColor"}, generated["color"])
        self.assertEqual(styles["backgroundLinearGradient"], generated["backgroundLinearGradient"])
        self.assertEqual(styles["boxShadow"], generated["boxShadow"])
        self.assertEqual(styles["border"], generated["border"])
        self.assertEqual(12, generated["padding"])


class CatalogMaterializationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.basic = read_json(CATALOGS_DIR / "kuikly_a2ui_catalog_v1_0.json")
        cls.products = {path.name: build_catalog(cls.basic, read_json(path), path.name)
                        for path in CATALOGS_DIR.glob("*_v1_0.json")}

    def test_extensions_are_independent_leaves_with_nonmatching_empty_unions(self):
        components = self.products["custom_components_catalog_v1_0.json"]
        functions = self.products["custom_functions_catalog_v1_0.json"]
        self.assertEqual(set(CUSTOM_COMPONENTS), set(components["components"]))
        self.assertEqual({}, components["functions"])
        self.assertEqual({"not": {}}, components["$defs"]["anyFunction"])
        self.assertEqual(set(CUSTOM_FUNCTIONS), set(functions["functions"]))
        self.assertEqual({}, functions["components"])
        self.assertEqual({"not": {}}, functions["$defs"]["anyComponent"])
        self.assertEqual({"Weight", "anyComponent", "anyFunction"}, set(components["$defs"]))
        self.assertEqual({"anyComponent", "anyFunction"}, set(functions["$defs"]))

    def test_materialization_is_idempotent_and_does_not_mutate_inputs(self):
        for filename, first in self.products.items():
            with self.subTest(filename=filename):
                original = copy.deepcopy(first)
                self.assertEqual(first, build_catalog(self.basic, first, filename))
                self.assertEqual(original, first)
                self.assertEqual("1.0", first["protocolVersion"])
                self.assertEqual(filename, first["catalogId"])
                validate_references(first)

    def test_basic_component_schemas_are_restored_from_official_source(self):
        official = read_json(SPEC_ROOT / "catalogs/basic/v1/catalog.json")
        contaminated = copy.deepcopy(self.basic)
        contaminated["components"]["Text"]["properties"]["variant"]["enum"].append("unsupported_variant")
        contaminated["components"]["Icon"]["properties"]["name"]["oneOf"][0].pop("enum", None)
        contaminated["components"]["Icon"]["properties"]["size"] = {"type": "number"}
        contaminated["components"]["Text"]["properties"]["unapproved"] = {"type": "string"}
        original = copy.deepcopy(contaminated)
        product = build_catalog(contaminated, contaminated, "kuikly_a2ui_catalog_v1_0.json")
        self.assertEqual(original, contaminated)
        self.assertEqual(self.products["kuikly_a2ui_catalog_v1_0.json"], product)
        self.assertEqual(18, len(official["components"]))
        for name, definition in official["components"].items():
            with self.subTest(component=name):
                actual = copy.deepcopy(product["components"][name])
                self.assertIn("styles", actual["properties"])
                del actual["properties"]["styles"]
                if "properties" not in definition:
                    self.assertEqual({}, actual["properties"])
                    del actual["properties"]
                self.assertEqual(definition, actual)

    def test_table_leaf_matches_source_and_does_not_change_icon(self):
        product = self.products["kuikly_a2ui_catalog_v1_0.json"]
        source = read_json(CATALOGS_DIR.parents[1] / "ka2ui-harness/contracts/catalogs/kuikly-table-definition.json")
        self.assertEqual(source["components"]["Table"], product["components"]["Table"])
        props = product["components"]["Table"]["properties"]
        self.assertNotIn("rowKey", props)
        self.assertNotIn("selectedRowKeys", props)
        self.assertEqual({"type": "array", "items": {"type": "string"}}, props["rows"]["oneOf"][0]["items"])
        self.assertEqual({"title", "width", "align", "type"}, set(product["$defs"]["TableColumn"]["properties"]))
        self.assertNotIn("default", product["$defs"]["TableColumn"]["properties"]["width"])
        self.assertNotIn("default", product["$defs"]["TableColumn"]["properties"]["align"])
        self.assertEqual(80, product["$defs"]["TableOptions"]["properties"]["minColumnWidth"]["default"])
        self.assertEqual(320, product["$defs"]["TableOptions"]["properties"]["maxHeight"]["default"])
        self.assertEqual(["title"], product["$defs"]["TableColumn"]["required"])
        self.assertNotIn("selectionMode", product["$defs"]["TableOptions"]["properties"])
        self.assertNotIn("selectedRowColor", product["$defs"]["TableOptions"]["properties"])
        for name, definition in source["$defs"].items():
            self.assertEqual(definition, product["$defs"][name])
        self.assertEqual(1, product["$defs"]["anyComponent"]["oneOf"].count({"$ref": "#/components/Table"}))
        self.assertEqual(self.basic["components"]["Icon"], product["components"]["Icon"])
        self.assertNotIn("Table", self.products["custom_components_catalog_v1_0.json"]["components"])
        self.assertNotIn("Table", self.products["custom_functions_catalog_v1_0.json"]["components"])

    def test_side_effects_and_schema_only_rpc_have_renderer_only_permissions(self):
        functions = self.products["custom_functions_catalog_v1_0.json"]["functions"]
        self.assertEqual("rendererOnly", functions["fetchUser"]["allowedCallers"])
        self.assertEqual("rendererOnly", functions["logEvent"]["allowedCallers"])
        self.assertTrue(functions["logEvent"]["requiresUserActivation"])
        self.assertEqual("object", functions["fetchUser"]["returnType"])
        self.assertNotIn("native", functions["fetchUser"])
        for name in set(CUSTOM_FUNCTIONS) - {"fetchUser", "logEvent"}:
            self.assertEqual("rendererOrAgent", functions[name]["allowedCallers"])

    def test_cross_catalog_and_missing_local_refs_are_rejected(self):
        catalog = copy.deepcopy(self.products["custom_functions_catalog_v1_0.json"])
        catalog["functions"]["getGreeting"]["properties"]["args"]["properties"]["name"] = {"$ref": "custom_components_catalog_v1_0.json#/$defs/Weight"}
        with self.assertRaisesRegex(ValueError, "Cross-catalog"):
            validate_references(catalog)
        catalog["functions"]["getGreeting"]["properties"]["args"]["properties"]["name"] = {"$ref": "#/$defs/Missing"}
        with self.assertRaises(KeyError):
            validate_references(catalog)

    def test_materialize_only_writes_root_offline_catalog_products(self):
        with patch.object(Path, "read_text", return_value="stale"), \
                patch.object(Path, "mkdir", autospec=True) as mkdir, \
                patch.object(Path, "write_text", autospec=True) as write:
            materialize_catalogs()
        expected = {CATALOGS_DIR / filename for filename in self.products}
        self.assertEqual(expected, {call.args[0] for call in write.call_args_list})
        self.assertEqual(len(expected), write.call_count)
        self.assertEqual({CATALOGS_DIR}, {call.args[0] for call in mkdir.call_args_list})
        for call in write.call_args_list:
            self.assertEqual(self.products[call.args[0].name], json.loads(call.args[1]))
            self.assertEqual({"encoding": "utf-8"}, call.kwargs)

    def test_check_only_reads_root_catalog_products_without_writing(self):
        read_text = Path.read_text
        with patch.object(Path, "read_text", autospec=True, side_effect=read_text) as read, \
                patch.object(Path, "mkdir", autospec=True) as mkdir, \
                patch.object(Path, "write_text", autospec=True) as write:
            materialize_catalogs(check=True)
        self.assertEqual({CATALOGS_DIR / filename for filename in self.products},
                         {call.args[0] for call in read.call_args_list})
        self.assertEqual(len(self.products), read.call_count)
        mkdir.assert_not_called()
        write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
