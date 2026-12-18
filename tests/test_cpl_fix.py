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


def _footprint_block(ref, rotation_text, uuid_suffix):
    return (
        "\t(footprint \"Resistor_SMD:R_0805_2012Metric\"\n"
        "\t\t(layer \"F.Cu\")\n"
        f"\t\t(uuid \"b000000{uuid_suffix}-0000-4000-8000-000000000001\")\n"
        f"\t\t(at 10 10 {rotation_text})\n"
        f"\t\t(property \"Reference\" \"{ref}\" (at 0 -2.2 0) "
        "(layer \"F.SilkS\"))\n"
        "\t\t(property \"Value\" \"330R\" (at 0 2.2 0) (layer \"F.Fab\"))\n"
        "\t\t(attr smd)\n"
        "\t\t(pad \"1\" smd rect (at -0.95 0) (size 1.1 1.3) "
        "(layers \"F.Cu\") (net 0 \"\"))\n"
        "\t\t(pad \"2\" smd rect (at 0.95 0) (size 1.1 1.3) "
        "(layers \"F.Cu\") (net 0 \"\"))\n\t)\n")


def _board_with(*footprint_blocks):
    return (
        "(kicad_pcb\n\t(version 20240108)\n\t(generator \"pcbnew\")\n"
        "\t(layers\n\t\t(0 \"F.Cu\" signal)\n\t\t(31 \"B.Cu\" signal)\n\t)\n"
        "\t(net 0 \"\")\n" + "".join(footprint_blocks) + ")\n")


def _one_footprint_board(ref, rotation_text, uuid_suffix):
    return _board_with(_footprint_block(ref, rotation_text, uuid_suffix))


class AdversarialCplTest(unittest.TestCase):
    def test_rotation_not_rounded_to_360(self):
        # Adversarial review Minor-1: a stored 359.999999 must be
        # emitted as 359.999999, not rounded to "360" by %g formatting.
        cpl, _ = cpl_fix.generate_cpl(
            _one_footprint_board("R1", "359.999999", "1"), offsets={})
        rows = parse_cpl(cpl)
        self.assertEqual(rows["R1"][4], "359.999999")

    def test_duplicate_designators_flagged(self):
        # Adversarial review Minor-2: duplicate refs must be flagged
        # in coverage (TOP5_FIXES FIX-4 verify step), not passed
        # through silently.
        board = _board_with(_footprint_block("R1", "0", "1"),
                            _footprint_block("R1", "0", "2"))
        _, coverage = cpl_fix.generate_cpl(board, offsets={})
        self.assertEqual(coverage["duplicate_refs"], ["R1"])
        self.assertIn("DUPLICATE R1", cpl_fix.render_coverage_text(coverage))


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
