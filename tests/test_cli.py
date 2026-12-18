import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures"


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "fabready", *args],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)


class CliTest(unittest.TestCase):
    def test_bom_scrub_cli_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.json"
            proc = run_cli("bom-scrub", str(FIXTURES / "bom_adversarial.csv"),
                           "--json", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("REPORT ONLY", proc.stdout)
            report = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(report["summary"]["rows"], 6)

    def test_cpl_cli_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cpl.csv"
            cov = Path(tmp) / "coverage.json"
            proc = run_cli("cpl", str(FIXTURES / "board.kicad_pcb"),
                           "--offsets", str(FIXTURES / "offsets.json"),
                           "--out", str(out), "--json", str(cov))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out.read_text(encoding="utf-8").startswith(
                "Designator,Mid X,Mid Y,Layer,Rotation"))
            coverage = json.loads(cov.read_text(encoding="utf-8"))
            self.assertEqual(coverage["footprints_emitted"], 4)

    def test_missing_file_is_usage_error_3(self):
        proc = run_cli("bom-scrub", "/nonexistent/bom.csv")
        self.assertEqual(proc.returncode, 3)
        self.assertIn("usage error", proc.stderr)


if __name__ == "__main__":
    unittest.main()
