import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from fabready.fixes import outline_snap  # noqa: E402


def gr_line(x1, y1, x2, y2, layer="Edge.Cuts"):
    return (f'\t(gr_line (start {x1:g} {y1:g}) (end {x2:g} {y2:g}) '
            f'(stroke (width 0.1) (type default)) (layer "{layer}") '
            f'(uuid "00000000-0000-4000-8000-000000000000"))')


def board(*items):
    return ("(kicad_pcb\n\t(version 20240108)\n\t(generator \"pcbnew\")\n"
            + "\n".join(items) + "\n)\n")


def rect(x=0, y=0, w=50, h=30):
    return [gr_line(x, y, x + w, y), gr_line(x + w, y, x + w, y + h),
            gr_line(x + w, y + h, x, y + h), gr_line(x, y + h, x, y)]


def bottom_gap_board(gap_end_x=25.2):
    """50x30 outline whose bottom edge is split by a gap ending at
    x=25 / starting at gap_end_x (gap 0.2 mm by default, midpoint
    25.1). Includes decoys apply() must not touch: a silk gr_line at
    identical coordinates, gr_text with parentheses in its string,
    and distinctive spacing in one endpoint token."""
    return board(
        gr_line(0, 0, 25, 0, layer="F.SilkS"),
        '\t(gr_text "a (b)" (at 1 1) (layer "F.SilkS"))',
        '\t(gr_line (start 0 0) (end   25   0) '
        '(stroke (width 0.1) (type default)) (layer "Edge.Cuts"))',
        gr_line(gap_end_x, 0, 50, 0),
        gr_line(50, 0, 50, 30),
        gr_line(50, 30, 0, 30),
        gr_line(0, 30, 0, 0),
    )


class AnalyzeTest(unittest.TestCase):
    def test_snap_happy_path(self):
        report = outline_snap.analyze_outline(bottom_gap_board())
        self.assertEqual(report["verdict"], "snap", report["reason"])
        self.assertAlmostEqual(report["gap_mm"], 0.2)
        self.assertEqual(report["endpoints"], [[25.0, 0.0], [25.2, 0.0]])
        self.assertEqual(report["midpoint"], [25.1, 0.0])
        self.assertAlmostEqual(report["area_before_mm2"], 1500.0)
        self.assertAlmostEqual(report["area_after_mm2"], 1500.0)
        self.assertAlmostEqual(report["area_change_pct"], 0.0)
        self.assertEqual(len(report["edits"]), 2)

    def test_snap_corner_gap_on_large_board(self):
        # 100x100, gap up the left edge: area change 0.05% < 0.1%.
        text = board(gr_line(0, 0, 100, 0), gr_line(100, 0, 100, 100),
                     gr_line(100, 100, 0, 100), gr_line(0, 100, 0, 0.2))
        report = outline_snap.analyze_outline(text)
        self.assertEqual(report["verdict"], "snap", report["reason"])
        self.assertEqual(report["midpoint"], [0.0, 0.1])
        self.assertLess(report["area_change_pct"], 0.1)

    def test_already_closed_is_clean_noop(self):
        report = outline_snap.analyze_outline(board(*rect()))
        self.assertEqual(report["verdict"], "already_closed")
        self.assertEqual(report["edits"], [])
        self.assertAlmostEqual(report["area_before_mm2"], 1500.0)

    def test_gap_over_quarter_mm_abstains(self):
        report = outline_snap.analyze_outline(bottom_gap_board(26.0))
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("gap", report["reason"])
        self.assertAlmostEqual(report["gap_mm"], 1.0)
        self.assertEqual(report["edits"], [])

    def test_two_disjoint_chains_abstain(self):
        chain_a = rect(0, 0, 20, 20)[:3]      # open chain
        chain_b = rect(40, 0, 20, 20)[:3]     # second open chain
        report = outline_snap.analyze_outline(board(*(chain_a + chain_b)))
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("disjoint", report["reason"])

    def test_closed_loop_plus_open_chain_abstains(self):
        # Slot/notch candidate: never snapped in v1.
        slot = [gr_line(10, 10, 20, 10), gr_line(20, 10, 20, 20)]
        report = outline_snap.analyze_outline(board(*(rect() + slot)))
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("disjoint", report["reason"])

    def test_branching_vertex_abstains(self):
        items = rect() + [gr_line(0, 0, 10, 10)]  # degree 3 at (0, 0)
        report = outline_snap.analyze_outline(board(*items))
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("branching", report["reason"])

    def test_non_gr_line_edge_cuts_item_abstains(self):
        arc = ('\t(gr_arc (start 10 10) (mid 15 15) (end 20 10) '
               '(stroke (width 0.1) (type default)) (layer "Edge.Cuts"))')
        circle = ('\t(gr_circle (center 25 15) (end 28 15) '
                  '(stroke (width 0.1) (type default)) (layer "Edge.Cuts"))')
        text_item = '\t(gr_text "cut" (at 5 5) (layer "Edge.Cuts"))'
        for extra in (arc, circle, text_item):
            with self.subTest(extra=extra.split()[0]):
                report = outline_snap.analyze_outline(
                    board(*(rect() + [extra])))
                self.assertEqual(report["verdict"], "abstain")
                self.assertIn("unmodelled", report["reason"])

    def test_no_edge_cuts_abstains(self):
        report = outline_snap.analyze_outline(
            board(gr_line(0, 0, 10, 0, layer="F.SilkS")))
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("missing outline", report["reason"])

    def test_area_change_over_limit_abstains(self):
        # 1x1 board, 0.2 mm gap up the left edge: snapping cuts the
        # corner triangle, ~5% area change.
        text = board(gr_line(0, 0, 1, 0), gr_line(1, 0, 1, 1),
                     gr_line(1, 1, 0, 1), gr_line(0, 1, 0, 0.2))
        report = outline_snap.analyze_outline(text)
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("area change", report["reason"])
        self.assertGreaterEqual(report["area_change_pct"], 0.1)

    def test_self_intersection_after_snap_abstains(self):
        # Spiral chain: the straight-closed original is simple, but
        # moving both gap ends to (0, 0.1) swings the bottom edge up
        # across the slit wall at y=0.05.
        pts = [(0, 0), (10, 0), (10, 10), (1, 10), (1, 0.05),
               (9, 0.05), (9, 9), (0, 9), (0, 0.2)]
        items = [gr_line(*a, *b) for a, b in zip(pts, pts[1:])]
        report = outline_snap.analyze_outline(board(*items))
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("self-intersect", report["reason"])

    def test_unreadable_coordinates_abstain(self):
        bad = ('\t(gr_line (start x y) (end 25 0) '
               '(stroke (width 0.1) (type default)) (layer "Edge.Cuts"))')
        items = [bad] + rect()[1:]
        report = outline_snap.analyze_outline(board(*items))
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("unreadable", report["reason"])

    def test_degenerate_segment_abstains(self):
        items = [gr_line(0, 0, 25, 0), gr_line(25, 0, 25.005, 0),
                 gr_line(25.205, 0, 50, 0), gr_line(50, 0, 50, 30),
                 gr_line(50, 30, 0, 30), gr_line(0, 30, 0, 0)]
        report = outline_snap.analyze_outline(board(*items))
        self.assertEqual(report["verdict"], "abstain")
        self.assertIn("degenerate", report["reason"])


class ApplyTest(unittest.TestCase):
    def test_apply_snaps_and_preserves_rest_byte_for_byte(self):
        text = bottom_gap_board()
        edited = outline_snap.apply(text)
        # Both endpoints now exactly at the midpoint, spacing kept.
        self.assertIn("(end   25.1   0)", edited)
        self.assertIn("(start 25.1 0)", edited)
        # Undoing exactly those two token replacements reproduces the
        # input byte-for-byte: nothing else moved (silk decoy at the
        # same coordinates untouched).
        restored = (edited.replace("(end   25.1   0)", "(end   25   0)")
                          .replace("(start 25.1 0)", "(start 25.2 0)"))
        self.assertEqual(restored, text)
        # Closure within the 0.01 mm chaining tolerance (exact here).
        after = outline_snap.analyze_outline(edited)
        self.assertEqual(after["verdict"], "already_closed")
        self.assertTrue(outline_snap.verify(text, edited))

    def test_apply_abstains_instead_of_editing(self):
        for text in (bottom_gap_board(26.0), board(*rect())):
            with self.subTest(verdict=outline_snap.analyze_outline(text)["verdict"]):
                with self.assertRaises(outline_snap.AbstainError):
                    outline_snap.apply(text)

    def test_plan_contract(self):
        edits = outline_snap.plan(bottom_gap_board())
        self.assertEqual(len(edits), 2)
        planned = outline_snap.plan(bottom_gap_board(26.0))
        self.assertIsInstance(planned, outline_snap.Abstain)
        with self.assertRaises(outline_snap.AbstainError):
            outline_snap.apply(bottom_gap_board(26.0), planned)


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "fabready", *args],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)


class CliTest(unittest.TestCase):
    def _write_board(self, tmp, text):
        path = Path(tmp) / "board.kicad_pcb"
        path.write_text(text, encoding="utf-8")
        return path

    def test_cli_report_only_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            board_path = self._write_board(tmp, bottom_gap_board())
            before = board_path.read_text(encoding="utf-8")
            proc = run_cli("outline-snap", str(board_path))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("SNAP", proc.stdout)
            self.assertIn("Report only", proc.stdout)
            self.assertEqual([p.name for p in Path(tmp).iterdir()],
                             ["board.kicad_pcb"])
            self.assertEqual(board_path.read_text(encoding="utf-8"), before)

    def test_cli_out_writes_snapped_copy_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            board_path = self._write_board(tmp, bottom_gap_board())
            before = board_path.read_text(encoding="utf-8")
            out = Path(tmp) / "snapped.kicad_pcb"
            report_json = Path(tmp) / "report.json"
            proc = run_cli("outline-snap", str(board_path),
                           "--out", str(out), "--json", str(report_json))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("written to", proc.stdout)
            self.assertEqual(board_path.read_text(encoding="utf-8"), before)
            after = outline_snap.analyze_outline(
                out.read_text(encoding="utf-8"))
            self.assertEqual(after["verdict"], "already_closed")
            report = json.loads(report_json.read_text(encoding="utf-8"))
            self.assertEqual(report["verdict"], "snap")
            self.assertEqual(report["midpoint"], [25.1, 0.0])
            self.assertTrue(report["output"]["written"])

    def test_cli_out_same_path_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            board_path = self._write_board(tmp, bottom_gap_board())
            before = board_path.read_text(encoding="utf-8")
            proc = run_cli("outline-snap", str(board_path),
                           "--out", str(board_path))
            self.assertEqual(proc.returncode, 3)
            self.assertIn("usage error", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(board_path.read_text(encoding="utf-8"), before)

    def test_cli_abstain_writes_no_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            board_path = self._write_board(tmp, bottom_gap_board(26.0))
            out = Path(tmp) / "snapped.kicad_pcb"
            proc = run_cli("outline-snap", str(board_path),
                           "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("ABSTAIN", proc.stdout)
            self.assertIn("No file written", proc.stdout)
            self.assertFalse(out.exists())

    def test_cli_already_closed_writes_no_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            board_path = self._write_board(tmp, board(*rect()))
            out = Path(tmp) / "snapped.kicad_pcb"
            proc = run_cli("outline-snap", str(board_path),
                           "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("ALREADY CLOSED", proc.stdout)
            self.assertFalse(out.exists())

    def test_cli_missing_file_is_usage_error_3(self):
        proc = run_cli("outline-snap", "/nonexistent/board.kicad_pcb")
        self.assertEqual(proc.returncode, 3)
        self.assertIn("usage error", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_cli_crlf_board_stays_crlf(self):
        # Adversarial review M1: the byte-for-byte promise must hold
        # through the CLI — a CRLF board's snapped copy stays CRLF.
        with tempfile.TemporaryDirectory() as tmp:
            board_path = Path(tmp) / "board.kicad_pcb"
            board_path.write_bytes(
                bottom_gap_board().replace("\n", "\r\n").encode("utf-8"))
            out = Path(tmp) / "snapped.kicad_pcb"
            proc = run_cli("outline-snap", str(board_path),
                           "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = out.read_bytes()
            self.assertGreater(data.count(b"\r\n"), 0)
            self.assertEqual(data.count(b"\n"), data.count(b"\r\n"),
                             "every line ending must still be CRLF")
            # Input untouched, byte for byte.
            self.assertEqual(
                board_path.read_bytes(),
                bottom_gap_board().replace("\n", "\r\n").encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
