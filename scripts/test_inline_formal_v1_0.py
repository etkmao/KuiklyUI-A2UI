import json
import unittest

from migrate_inline_formal_v1_0 import ROOT, FILES, COMPOSE, encode_messages, extract, merge_template_colors, streams, sync_card_templates


class InlineFormalV10Test(unittest.TestCase):
    def test_language_decoded_sources_contain_all_188_envelopes(self):
        decoded = streams()
        self.assertEqual(15, len(decoded))
        self.assertEqual(188, sum(len(stream["messages"]) for stream in decoded))
        for stream in decoded:
            self.assertTrue(all(message["version"] == "1.0" for message in stream["messages"]), stream["file"])

    def test_four_platform_card_streams_are_identical(self):
        decoded = {stream["file"]: stream["messages"] for stream in streams()}
        reference = decoded[FILES[0]]
        self.assertEqual(40, len(reference))
        for relative in (FILES[3], FILES[6], FILES[9]):
            self.assertEqual(reference, decoded[relative], relative)

    def test_component_references_exist_and_ids_do_not_collide(self):
        for stream in streams():
            definitions = {}
            for envelope in stream["messages"]:
                update = envelope.get("updateComponents")
                if update:
                    surface = update["surfaceId"]
                    components = update["components"]
                    self.assertEqual(len(components), len({component["id"] for component in components}), stream["file"])
                    definitions.setdefault(surface, {}).update({component["id"]: component for component in components})
            for surface, components in definitions.items():
                for component in components.values():
                    children = component.get("children", [])
                    references = children if isinstance(children, list) else [children["componentId"]]
                    references += [component[field] for field in ("child", "trigger", "content") if field in component]
                    for reference in references:
                        self.assertIn(reference, components, (stream["file"], surface, component["id"]))

    def test_swift_and_arkts_escaped_multiline_content_is_actual_json_text(self):
        decoded = {stream["file"]: stream["messages"] for stream in streams()}
        def descriptions(relative):
            return [component["text"] for message in decoded[relative]
                    for component in message.get("updateComponents", {}).get("components", []) if component.get("component") == "Text"]
        self.assertEqual(descriptions(FILES[0]), descriptions(FILES[3]))
        self.assertEqual(descriptions(FILES[0]), descriptions(FILES[6]))
        self.assertTrue(any("38" in str(text) for text in descriptions(FILES[0])))

    def test_compose_variable_interpolation_is_preserved(self):
        source = (ROOT / COMPOSE).read_text()
        _, messages = extract(COMPOSE, source)
        self.assertEqual(2, len(messages))
        self.assertEqual("compose_weather_surface", messages[0]["createSurface"]["surfaceId"])
        self.assertIn("protocolConfig(A2UIProtocolVersion.V1_0", source)

    def test_canonical_templates_are_current_without_writing_files(self):
        sync_card_templates(check=True)

    def test_canonical_color_merge_preserves_platform_content_and_layout(self):
        reference = [{"id": "title", "component": "Text", "text": "Weather", "styles": {"color": "basic_text_primary", "fontSize": 15}}]
        current = [{"id": "title", "component": "Text", "text": "### Weather", "styles": {"color": "#FFFFFF", "fontSize": 18}}]
        result = merge_template_colors(reference, current)
        self.assertEqual("basic_text_primary", result[0]["styles"]["color"])
        self.assertEqual("### Weather", result[0]["text"])
        self.assertEqual(18, result[0]["styles"]["fontSize"])
        self.assertEqual("#FFFFFF", current[0]["styles"]["color"])
        self.assertEqual("Weather", reference[0]["text"])
        with self.assertRaisesRegex(ValueError, "structure"):
            merge_template_colors(reference, [])

    def test_language_encoding_preserves_non_json_native_colors_and_escaping(self):
        envelope = {"version": "1.0", "createSurface": {"surfaceId": "card-%SEQ%", "catalogId": "kuikly_a2ui_catalog_v1_0.json",
                    "components": [{"id": "title", "component": "Text", "text": "quote ' and newline\n", "styles": {"color": "basic_text_primary"}}]}}
        for relative in (FILES[0], FILES[3], FILES[6]):
            with self.subTest(relative=relative):
                literal = json.dumps(envelope, ensure_ascii=False, indent=2)
                if relative.endswith(".ets"):
                    source = "const TEST_JSON: string = '" + json.dumps(envelope).replace("\\", "\\\\").replace("'", "\\'") + "';\nconst nativeColor = '#FFFFFF';"
                else:
                    if relative.endswith(".swift"):
                        literal = literal.replace("\\", "\\\\")
                    source = 'val TEST_JSON = """\n' + literal + '\n"""\nval nativeColor = "#FFFFFF"'
                records, messages = extract(relative, source)
                updated = encode_messages(relative, source, records, messages)
                self.assertEqual(messages, extract(relative, updated)[1])
                self.assertEqual(source[source.index("nativeColor"):], updated[updated.index("nativeColor"):])
                self.assertEqual(source.count("%SEQ%"), updated.count("%SEQ%"))


if __name__ == "__main__":
    unittest.main()
