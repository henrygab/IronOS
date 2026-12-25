import importlib.util
import io
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "prepare_build_matrix.py"
SPEC = importlib.util.spec_from_file_location("prepare_build_matrix", SCRIPT)
matrix_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(matrix_module)


class PrepareBuildMatrixTests(unittest.TestCase):
    def parse(self, text):
        return matrix_module.parse_config(text)

    def test_defaults_and_all_models(self):
        entries = matrix_module.prepare_matrix()
        self.assertEqual(
            [entry["model"] for entry in entries],
            [
                "TS100",
                "TS80",
                "TS80P",
                "Pinecil",
                "MHP30",
                "Pinecilv2",
                "Pinecilv2",
                "S60",
                "S60P",
                "T55",
                "S99",
                "Si012ProMax",
                "TS101",
                "HS01",
            ],
        )
        self.assertEqual(
            entries[5],
            {"model": "Pinecilv2", "variant": "Pinecilv2", "options": []},
        )
        self.assertEqual(
            entries[6],
            {
                "model": "Pinecilv2",
                "variant": "Pinecilv2_ws2812b",
                "options": ["ws2812b_enable=1"],
            },
        )
        self.assertTrue(
            all(
                entry["options"] == []
                for entry in entries
                if entry["variant"] == entry["model"]
            )
        )

    def test_output_normalization_preserves_spaced_option(self):
        entries = self.parse(
            '[{"model":"Pinecil","variant":"v1","options":"English US"},]'
        )
        output = io.StringIO()
        matrix_module.write_github_output(output, entries)
        self.assertEqual(
            output.getvalue(),
            'matrix=[{"model":"Pinecil","variant":"v1","options":["English US"]}]\n',
        )
        self.assertEqual(entries[0]["options"], ["English US"])

    def test_ws2812b_variant_is_selectable_case_insensitively(self):
        self.assertEqual(
            matrix_module.prepare_matrix("pinecilv2_WS2812B", True),
            [
                {
                    "model": "Pinecilv2",
                    "variant": "Pinecilv2_ws2812b",
                    "options": ["ws2812b_enable=1"],
                }
            ],
        )

    def test_selection_uses_unicode_casefold(self):
        entries = self.parse('[{"model":"TS100","variant":"Straße"}]')
        self.assertEqual(
            matrix_module.select_variants(entries, "STRASSE", True), entries
        )

    def test_casefold_variant_collisions_include_defaulted_variants(self):
        with self.assertRaisesRegex(matrix_module.VariantConfigError, "collides"):
            self.parse('[{"model":"TS100"},{"model":"TS80","variant":"ts100"}]')
        with self.assertRaisesRegex(matrix_module.VariantConfigError, "collides"):
            self.parse(
                '[{"model":"TS100","variant":"Straße"},{"model":"TS80","variant":"STRASSE"}]'
            )

    def test_artifact_name_collisions_are_rejected(self):
        with self.assertRaisesRegex(matrix_module.VariantConfigError, "artifact name"):
            self.parse(
                '[{"model":"Pinecil","variant":"v1"},{"model":"TS100","variant":"v1_multi-lang"}]'
            )

    def test_malformed_types_and_fields_are_rejected(self):
        invalid_configs = [
            '{"model":"TS100"}',
            '[null]',
            '[]',
            '[{"variant":"v1"}]',
            '[{"model":""}]',
            '[{"model":"TS100","variant":7}]',
            '[{"model":"TS100","options":7}]',
            '[{"model":"TS100","options":["ok",false]}]',
            '[{"model":"TS100","unexpected":true}]',
        ]
        for config in invalid_configs:
            with self.subTest(config=config), self.assertRaises(
                matrix_module.VariantConfigError
            ):
                self.parse(config)

    def test_duplicate_object_keys_are_rejected(self):
        for config in (
            '[{"model":"TS100","model":"Pinecil"}]',
            '[{"model":"TS100","variant":"v1","variant":"v2"}]',
        ):
            with self.subTest(config=config), self.assertRaisesRegex(
                matrix_module.VariantConfigError, "Duplicate key"
            ):
                self.parse(config)

    def test_unknown_and_required_empty_selection_fail(self):
        entries = self.parse('[{"model":"TS100"}]')
        with self.assertRaisesRegex(matrix_module.VariantConfigError, "Unknown variant"):
            matrix_module.select_variants(entries, "missing")
        with self.assertRaisesRegex(matrix_module.VariantConfigError, "required"):
            matrix_module.select_variants(entries, "", True)

    def test_empty_optional_selection_selects_all(self):
        entries = self.parse('[{"model":"TS100"},{"model":"TS80"}]')
        self.assertEqual(matrix_module.select_variants(entries, "", False), entries)

    def test_jsonc_trailing_comma(self):
        self.assertEqual(
            self.parse('[{"model":"TS100",},]'),
            [{"model": "TS100", "variant": "TS100", "options": []}],
        )


if __name__ == "__main__":
    unittest.main()
