import csv
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from fabready.fixes import cpl_fix

FIXTURES = Path(__file__).parent / "fixtures"
PREFLIGHT_SAMPLES = (Path.home() / "workspace" / "agentic-spikes" /
                     "kicad-preflight-src" / "samples")


def parse_cpl(text):
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"], rows[0]
    return {r[0]: r for r in rows[1:]}


class SyntheticBoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cpl, cls.coverage = cpl_fix.generate_cpl_file(
            FIXTURES / "board.kicad_pcb", offsets_path=FIXTURES / "offsets.json")
        cls.rows = parse_cpl(cls.cpl)

    def test_header_and_emitted_refs(self):
        self.assertEqual(set(self.rows), {"U1", "R1", "D1", "C1"})

    def test_known_offset_applied(self):
        # U1: stored 90 + fixture offset 90 = 180
        self.assertEqual(self.rows["U1"][4], "180")
        self.assertEqual(self.coverage["with_known_offset"], 1)
        self.assertEqual(self.coverage["known_offset_pct"], 25.0)

    def test_unknown_offset_zero_and_flagged(self):
        self.assertEqual(self.rows["R1"][4], "0")  # stored 0, unchanged
        flagged = {f["ref"] for f in self.coverage["flagged_unknowns"]}
        self.assertEqual(flagged, {"R1", "D1", "C1"})

    def test_polarised_unknown_flagged_not_rotated(self):
        # D1 LED: stored rotation 180 must pass through untouched,
        # and the flag must call out polarisation explicitly.
        self.assertEqual(self.rows["D1"][4], "180")
        d1 = [f for f in self.coverage["flagged_unknowns"] if f["ref"] == "D1"][0]
        self.assertTrue(d1["polarised"])
        self.assertIn("never assumed symmetric", d1["reason"])

    def test_bottom_side_footprint(self):
        # C1 on B.Cu: Layer Bottom, stored rotation 270 unchanged
        # (KiCad stores bottom footprints pre-mirrored), position as stored.
        self.assertEqual(self.rows["C1"][3], "Bottom")
        self.assertEqual(self.rows["C1"][4], "270")
        self.assertEqual(self.rows["C1"][1], "40.0000")
        self.assertEqual(self.rows["C1"][2], "20.0000")
        c1 = [f for f in self.coverage["flagged_unknowns"] if f["ref"] == "C1"][0]
        self.assertTrue(c1["polarised"])  # tantalum / CP_Elec

    def test_positions_and_top_layer(self):
        self.assertEqual(self.rows["U1"][1:4], ["10.0000", "10.0000", "Top"])

    def test_excluded_and_skipped_listed_not_emitted(self):
        excluded = {e["ref"]: e["reason"] for e in self.coverage["excluded"]}
        self.assertEqual(excluded.get("MH1"), "board_only")
        self.assertEqual(excluded.get("TP1"), "exclude_from_pos_files")
        skipped_refs = {s.get("ref") for s in self.coverage["skipped"]}
        self.assertIn("R9", skipped_refs)  # footprint with no (at ...)

    def test_default_empty_table_flags_everything(self):
        _, coverage = cpl_fix.generate_cpl_file(FIXTURES / "board.kicad_pcb")
        self.assertEqual(coverage["with_known_offset"], 0)
        self.assertEqual(coverage["known_offset_pct"], 0.0)
        self.assertEqual(coverage["unknown_offset"], 4)


@unittest.skipUnless(PREFLIGHT_SAMPLES.exists(), "Preflight samples not present")
class PreflightSampleBoardTest(unittest.TestCase):
    def test_good_sample_board_cpl(self):
        cpl, coverage = cpl_fix.generate_cpl_file(
            PREFLIGHT_SAMPLES / "good" / "led-board.kicad_pcb")
        rows = parse_cpl(cpl)
        self.assertEqual(set(rows), {"J1", "R1", "D1", "D2", "SW1"})
        self.assertTrue(all(r[3] == "Top" for r in rows.values()))
        self.assertEqual(rows["J1"][1:3], ["20.0000", "30.0000"])
        # bundled offset table is empty: everything flagged, nothing rotated
        self.assertEqual(coverage["known_offset_pct"], 0.0)
        self.assertEqual(coverage["unknown_offset"], 5)


if __name__ == "__main__":
    unittest.main()
