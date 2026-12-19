import copy
import csv
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from fabready.fixes import bom_scrub

FIXTURES = Path(__file__).parent / "fixtures"
PREFLIGHT_SAMPLES = (Path.home() / "workspace" / "agentic-spikes" /
                     "kicad-preflight-src" / "samples")


class DatasetValidationTest(unittest.TestCase):
    """Adversarial review M2: a structurally malformed dataset must be
    refused with ValueError (CLI maps it to a clean usage error, exit
    3) — never an AttributeError traceback."""

    def _dataset_file(self, tmp, obj):
        import tempfile  # noqa: F401  (kept local to this class)
        path = Path(tmp) / "ds.json"
        path.write_text(json.dumps(obj), encoding="utf-8")
        return path

    def test_parts_not_objects_refused(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = self._dataset_file(
                tmp, {"name": "SAMPLE x", "parts": [42]})
            with self.assertRaises(ValueError):
                bom_scrub.load_sample_dataset(path)

    def test_parts_not_a_list_refused(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = self._dataset_file(
                tmp, {"name": "SAMPLE x", "parts": {"a": 1}})
            with self.assertRaises(ValueError):
                bom_scrub.load_sample_dataset(path)

    def test_alternates_not_an_object_refused(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = self._dataset_file(
                tmp, {"name": "SAMPLE x", "parts": [],
                      "alternates_by_lcsc": [1, 2]})
            with self.assertRaises(ValueError):
                bom_scrub.load_sample_dataset(path)


def codes(report):
    return [f["code"] for f in report["flagged"]]


def would_types(report):
    return [w["type"] for w in report["would_change"]]


class AdversarialBomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = bom_scrub.scrub_bom_file(FIXTURES / "bom_adversarial.csv")

    def test_report_only_and_live_unavailable(self):
        self.assertEqual(self.report["mode"], "report-only")
        self.assertEqual(self.report["live_lcsc"]["status"], "unavailable")
        self.assertIn("SAMPLE", self.report["dataset"]["name"])

    def test_placeholder_mpn_flagged(self):
        self.assertIn("BOM_PLACEHOLDER_MPN", codes(self.report))

    def test_quantity_mismatch_flagged_and_fix_proposed(self):
        self.assertIn("BOM_QUANTITY_MISMATCH", codes(self.report))
        fixes = [w for w in self.report["would_change"]
                 if w["type"] == "fix_quantity"]
        self.assertEqual(len(fixes), 1)
        self.assertEqual(fixes[0]["to"], 1)  # R1 row: qty 5 -> 1 ref

    def test_missing_both_numbers_flagged(self):
        self.assertIn("BOM_MISSING_MPN", codes(self.report))
        self.assertIn("BOM_MISSING_LCSC", codes(self.report))

    def test_identical_duplicate_ref_merge_proposed(self):
        self.assertIn("merge_duplicate_reference_rows", would_types(self.report))

    def test_obsolete_sample_part_gets_exact_substitution_proposal(self):
        subs = [w for w in self.report["would_change"]
                if w["type"] == "substitute_lcsc"]
        self.assertEqual(len(subs), 1)
        self.assertEqual(subs[0]["from"], "C96591")
        self.assertEqual(subs[0]["to"], "C990001")
        self.assertIn("PART_OBSOLETE_SAMPLE", codes(self.report))

    def test_low_stock_flagged_without_substitution(self):
        self.assertIn("PART_LOW_STOCK_SAMPLE", codes(self.report))
        # R2 / C21190 is low-stock only: no substitution may be proposed
        self.assertFalse(any(w.get("from") == "C21190"
                             for w in self.report["would_change"]))

    def test_apply_abstains(self):
        with self.assertRaises(bom_scrub.ReportOnlyError):
            bom_scrub.apply("anything")


class ThroughHoleBomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        # The stock fixture is CSV, but the sample loader takes JSON with
        # numeric stock levels. Keep the conversion local to this test.
        with (FIXTURES / "parts_th.csv").open(encoding="utf-8", newline="") as f:
            parts = [dict(row, stock=int(row["stock"])) for row in csv.DictReader(f)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "parts.json"
            path.write_text(json.dumps({"name": "SAMPLE through-hole stock",
                                        "parts": parts}), encoding="utf-8")
            dataset = bom_scrub.load_sample_dataset(path)
            cls.report = bom_scrub.scrub_bom_file(FIXTURES / "bom_th.csv",
                                                  dataset=dataset)

    def test_report_discloses_offline_sample(self):
        self.assertEqual(self.report["mode"], "report-only")
        self.assertEqual(self.report["live_lcsc"]["status"], "unavailable")
        text = bom_scrub.render_text(self.report)
        self.assertIn("Dataset: SAMPLE through-hole stock", text)
        self.assertIn("Live LCSC: UNAVAILABLE", text)

    def test_lcsc_stock_and_missing_number(self):
        rows = {row["refs"][0]: row for row in self.report["rows"]}
        self.assertEqual(rows["U1"]["dataset"]["matched_by"], "lcsc")
        self.assertEqual(rows["U1"]["dataset"]["stock"], 120)
        self.assertEqual(rows["U1"]["issues"], [])
        self.assertEqual(rows["D1"]["dataset"]["stock"], 0)
        self.assertIn("PART_OUT_OF_STOCK_SAMPLE",
                      [issue["code"] for issue in rows["D1"]["issues"]])
        # A sample MPN match is not a supplied MPN-to-LCSC mapping.
        self.assertEqual(rows["SW1"]["dataset"]["matched_by"], "mpn")
        self.assertIn("BOM_MISSING_LCSC",
                      [issue["code"] for issue in rows["SW1"]["issues"]])

    def test_only_repeated_reference_gets_a_merge(self):
        # D2 and D3 share a part number but are distinct LEDs.
        proposals = [(w["type"], w["refs"]) for w in self.report["would_change"]]
        self.assertEqual(proposals, [("merge_duplicate_reference_rows", ["R1"])])


class FillAndAmbiguityTest(unittest.TestCase):
    BOM = ("Reference,Quantity,Value,Footprint,MPN\n"
           "R1,1,330R,Resistor_SMD:R_0805_2012Metric,RC0805FR-07330RL\n")

    def test_fill_lcsc_only_with_unique_supplied_mapping(self):
        report = bom_scrub.scrub_bom_text(
            self.BOM, mpn_to_lcsc={"RC0805FR-07330RL": "C17630"})
        fills = [w for w in report["would_change"] if w["type"] == "fill_lcsc"]
        self.assertEqual(len(fills), 1)
        self.assertEqual(fills[0]["to"], "C17630")

    def test_no_mapping_no_fill_just_flag(self):
        report = bom_scrub.scrub_bom_text(self.BOM)
        self.assertNotIn("fill_lcsc", would_types(report))
        self.assertIn("BOM_MISSING_LCSC", codes(report))

    def _dataset_with_alternates(self, alternates):
        meta, by_mpn, by_lcsc, _ = bom_scrub.load_sample_dataset()
        return meta, by_mpn, by_lcsc, {"c96591": alternates}

    def test_ambiguous_candidates_flagged_none_picked(self):
        cand = {"mpn": "X", "lcsc": "C990001", "value": "LED Green",
                "tolerance": "", "footprint": "0805", "pin_count": 2,
                "status": "active", "stock": 100, "basic": True}
        cand2 = dict(cand, mpn="Y", lcsc="C990002")
        dataset = self._dataset_with_alternates([cand, cand2])
        bom = ("Comment,Designator,Footprint,LCSC Part #,MPN,Quantity\n"
               "LED Green,\"D1,D2\",0805,C96591,LTST-C170KGKT,2\n")
        report = bom_scrub.scrub_bom_text(bom, dataset=dataset)
        self.assertIn("SUBSTITUTION_AMBIGUOUS", codes(report))
        self.assertNotIn("substitute_lcsc", would_types(report))

    def test_near_match_candidate_never_substituted(self):
        cand = {"mpn": "X", "lcsc": "C990009", "value": "LED Green",
                "tolerance": "", "footprint": "0603", "pin_count": 2,
                "status": "active", "stock": 100, "basic": True}
        dataset = self._dataset_with_alternates([cand])
        bom = ("Comment,Designator,Footprint,LCSC Part #,MPN,Quantity\n"
               "LED Green,\"D1,D2\",0805,C96591,LTST-C170KGKT,2\n")
        report = bom_scrub.scrub_bom_text(bom, dataset=dataset)
        self.assertIn("SUBSTITUTION_NONE_EXACT", codes(report))
        self.assertNotIn("substitute_lcsc", would_types(report))

    def test_unlabelled_dataset_refused(self):
        bad = FIXTURES / "unlabelled_dataset.json"
        bad.write_text(json.dumps({"name": "mystery data", "parts": []}),
                       encoding="utf-8")
        try:
            with self.assertRaises(ValueError):
                bom_scrub.load_sample_dataset(bad)
        finally:
            bad.unlink()


@unittest.skipUnless(PREFLIGHT_SAMPLES.exists(), "Preflight samples not present")
class PreflightSamplesTest(unittest.TestCase):
    def test_good_bom_has_no_quantity_mismatch(self):
        report = bom_scrub.scrub_bom_file(PREFLIGHT_SAMPLES / "good" / "bom.csv")
        self.assertNotIn("BOM_QUANTITY_MISMATCH", codes(report))
        self.assertNotIn("BOM_DUPLICATE_REFERENCE", codes(report))

    def test_broken_bom_quantity_and_missing_mpn(self):
        report = bom_scrub.scrub_bom_file(PREFLIGHT_SAMPLES / "broken" / "bom.csv")
        self.assertIn("BOM_QUANTITY_MISMATCH", codes(report))  # D1,D2 qty 3
        self.assertIn("BOM_MISSING_MPN", codes(report))        # SW1 blank MPN


if __name__ == "__main__":
    unittest.main()
