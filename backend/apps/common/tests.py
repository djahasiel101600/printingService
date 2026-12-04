"""Unit tests for the shared validation-criteria engine (no database needed)."""
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from apps.common.criteria import (
    CriterionUpload,
    CriteriaConflictError,
    criterion_needs_dimensions,
    evaluate_rules,
    humanize_rules,
    merge_rules,
    validate_validation_criteria,
)


class ValidateCriteriaSchemaTests(SimpleTestCase):
    def test_empty_list_is_valid(self):
        validate_validation_criteria([])

    def test_accepts_every_registered_type(self):
        validate_validation_criteria([
            {"type": "minimum_files", "value": 2},
            {"type": "required_file_type", "accept": ["image/jpeg", "image/png"]},
            {"type": "minimum_file_size", "bytes": 10_240},
            {"type": "maximum_file_size", "bytes": 5_242_880},
            {"type": "min_resolution", "width": 600, "height": 600},
            {"type": "required_fields", "fields": ["guest_name", "instructions"]},
        ])

    def test_rejects_non_list(self):
        with self.assertRaises(ValidationError):
            validate_validation_criteria({"type": "minimum_files", "value": 1})

    def test_rejects_unknown_type(self):
        with self.assertRaises(ValidationError):
            validate_validation_criteria([{"type": "max_files", "value": 1}])

    def test_rejects_duplicate_types(self):
        with self.assertRaises(ValidationError):
            validate_validation_criteria([
                {"type": "minimum_files", "value": 1},
                {"type": "minimum_files", "value": 2},
            ])

    def test_rejects_bad_params(self):
        for rule in (
            {"type": "minimum_files", "value": 0},
            {"type": "minimum_files", "value": "2"},
            {"type": "minimum_files", "value": True},
            {"type": "required_file_type", "accept": []},
            {"type": "required_file_type", "accept": ["application/x-msdownload"]},
            {"type": "minimum_file_size", "bytes": 0},
            {"type": "min_resolution", "width": -5, "height": 10},
            {"type": "min_resolution", "width": 1},
            {"type": "required_fields", "fields": ["password"]},
            {"type": "required_fields", "fields": []},
        ):
            with self.subTest(rule=rule):
                with self.assertRaises(ValidationError):
                    validate_validation_criteria([rule])

    def test_rejects_too_many_rules(self):
        # The count cap is checked before types, so repeated valid shapes
        # isolate the "at most 10 rules" rejection.
        rules = [{"type": "minimum_files", "value": index + 1} for index in range(11)]
        with self.assertRaises(ValidationError):
            validate_validation_criteria(rules)


class MergeRulesTests(SimpleTestCase):
    def test_empty_inputs(self):
        self.assertEqual(merge_rules([], None), [])

    def test_disjoint_rules_union(self):
        merged = merge_rules(
            [{"type": "minimum_files", "value": 1}],
            [{"type": "min_resolution", "width": 600, "height": 600}],
        )
        self.assertEqual(len(merged), 2)

    def test_strictest_bounds_win(self):
        merged = merge_rules(
            [
                {"type": "minimum_files", "value": 1},
                {"type": "minimum_file_size", "bytes": 1_024},
                {"type": "maximum_file_size", "bytes": 5_000_000},
                {"type": "min_resolution", "width": 600, "height": 600},
                {"type": "required_file_type", "accept": ["image/jpeg", "image/png"]},
                {"type": "required_fields", "fields": ["guest_name"]},
            ],
            [
                {"type": "minimum_files", "value": 3},
                {"type": "minimum_file_size", "bytes": 10_240},
                {"type": "maximum_file_size", "bytes": 2_000_000},
                {"type": "min_resolution", "width": 500, "height": 900},
                {"type": "required_file_type", "accept": ["image/jpeg", "image/webp"]},
                {"type": "required_fields", "fields": ["instructions"]},
            ],
        )
        by_type = {rule["type"]: rule for rule in merged}
        self.assertEqual(by_type["minimum_files"]["value"], 3)
        self.assertEqual(by_type["minimum_file_size"]["bytes"], 10_240)
        self.assertEqual(by_type["maximum_file_size"]["bytes"], 2_000_000)
        self.assertEqual(by_type["min_resolution"], {**by_type["min_resolution"], "width": 600, "height": 900})
        self.assertEqual(by_type["required_file_type"]["accept"], ["image/jpeg"])
        self.assertEqual(set(by_type["required_fields"]["fields"]), {"guest_name", "instructions"})

    def test_empty_intersection_conflicts(self):
        with self.assertRaises(CriteriaConflictError):
            merge_rules(
                [{"type": "required_file_type", "accept": ["image/jpeg"]}],
                [{"type": "required_file_type", "accept": ["application/pdf"]}],
            )

    def test_first_custom_message_survives_merge(self):
        merged = merge_rules(
            [{"type": "minimum_files", "value": 1, "message": "Bring your photo."}],
            [{"type": "minimum_files", "value": 2}],
        )
        self.assertEqual(merged[0]["message"], "Bring your photo.")
        self.assertEqual(merged[0]["value"], 2)


class EvaluateRulesTests(SimpleTestCase):
    def test_empty_rules_pass(self):
        self.assertEqual(evaluate_rules([], uploads=[]), [])

    def test_minimum_files(self):
        failures = evaluate_rules(
            [{"type": "minimum_files", "value": 2}],
            uploads=[CriterionUpload(size=10, content_type="image/jpeg")],
        )
        self.assertEqual([f.type for f in failures], ["minimum_files"])
        self.assertEqual(failures[0].required, 2)
        self.assertEqual(failures[0].actual, 1)

    def test_required_file_type(self):
        rules = [{"type": "required_file_type", "accept": ["image/jpeg", "image/png"]}]
        ok = evaluate_rules(rules, uploads=[CriterionUpload(size=10, content_type="image/png")])
        self.assertEqual(ok, [])
        bad = evaluate_rules(rules, uploads=[CriterionUpload(size=10, content_type="application/pdf")])
        self.assertEqual([f.type for f in bad], ["required_file_type"])
        self.assertEqual(bad[0].actual, ["application/pdf"])

    def test_size_bounds(self):
        uploads = [CriterionUpload(size=500, content_type="image/jpeg")]
        self.assertTrue(evaluate_rules([{"type": "minimum_file_size", "bytes": 1_024}], uploads=uploads))
        self.assertEqual(evaluate_rules([{"type": "maximum_file_size", "bytes": 1_024}], uploads=uploads), [])

    def test_min_resolution(self):
        rules = [{"type": "min_resolution", "width": 600, "height": 600}]
        small = CriterionUpload(size=10, content_type="image/jpeg", width=400, height=800)
        big = CriterionUpload(size=10, content_type="image/jpeg", width=600, height=601)
        self.assertTrue(evaluate_rules(rules, uploads=[small]))
        self.assertEqual(evaluate_rules(rules, uploads=[big]), [])

    def test_min_resolution_fails_non_image(self):
        rules = [{"type": "min_resolution", "width": 600, "height": 600}]
        pdf = CriterionUpload(size=10, content_type="application/pdf")
        failures = evaluate_rules(rules, uploads=[pdf])
        self.assertEqual([f.type for f in failures], ["min_resolution"])

    def test_min_resolution_skips_unknown_dimensions(self):
        # Stored files on the re-upload path keep their creation-time verdict.
        rules = [{"type": "min_resolution", "width": 600, "height": 600}]
        legacy = CriterionUpload(size=10, content_type="image/jpeg")
        self.assertEqual(evaluate_rules(rules, uploads=[legacy]), [])

    def test_required_fields(self):
        rules = [{"type": "required_fields", "fields": ["guest_name", "instructions"]}]
        failures = evaluate_rules(
            rules, uploads=[], field_values={"guest_name": "Juan", "instructions": "  "},
        )
        self.assertEqual([f.type for f in failures], ["required_fields"])
        self.assertEqual(failures[0].actual, ["instructions"])

    def test_custom_message_used_as_hint(self):
        rules = [{"type": "minimum_files", "value": 1, "message": "A photo is required."}]
        failures = evaluate_rules(rules, uploads=[])
        self.assertEqual(failures[0].hint, "A photo is required.")


class HumanizeTests(SimpleTestCase):
    def test_hints_render_each_type(self):
        hints = humanize_rules([
            {"type": "minimum_files", "value": 1},
            {"type": "required_file_type", "accept": ["image/jpeg", "image/png"]},
            {"type": "min_resolution", "width": 600, "height": 600},
            {"type": "maximum_file_size", "bytes": 5_242_880},
            {"type": "required_fields", "fields": ["guest_name"]},
        ])
        joined = " ".join(hints)
        self.assertIn("at least 1 file", joined)
        self.assertIn("JPEG", joined)
        self.assertIn("600×600", joined)
        self.assertIn("5 MB", joined)
        self.assertIn("your name", joined)

    def test_needs_dimensions_flag(self):
        self.assertFalse(criterion_needs_dimensions([{"type": "minimum_files", "value": 1}]))
        self.assertTrue(criterion_needs_dimensions([{"type": "min_resolution", "width": 1, "height": 1}]))
