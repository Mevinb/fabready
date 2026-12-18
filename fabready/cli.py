"""FabReady CLI.

    python -m fabready bom-scrub BOM.csv [--dataset PATH] [--json PATH]
    python -m fabready cpl BOARD.kicad_pcb [--offsets PATH]
                           [--out CPL.csv] [--json PATH]

Exit codes follow Preflight's convention: 0 = ran (findings are data,
not failures), 3 = usage error (unreadable input, missing engine).
Nothing here makes a network call, edits a BOM, or edits a board file:
bom-scrub is report-only and cpl writes only the new CPL file named by
--out (or stdout).
"""

import argparse
import json
import sys
from pathlib import Path

from . import preflight_bridge
from .fixes import bom_scrub, cpl_fix


def _write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fabready")
    sub = parser.add_subparsers(dest="command", required=True)

    p_bom = sub.add_parser("bom-scrub", help="FIX-5 BOM scrub (report-only)")
    p_bom.add_argument("bom")
    p_bom.add_argument("--dataset", default=None,
                       help="SAMPLE fixture dataset JSON (default: bundled)")
    p_bom.add_argument("--json", default=None, help="also write JSON report here")

    p_cpl = sub.add_parser("cpl", help="FIX-4 generate JLCPCB CPL")
    p_cpl.add_argument("pcb")
    p_cpl.add_argument("--offsets", default=None,
                       help="rotation offset table (default: fabready/data/cpl_offsets.json)")
    p_cpl.add_argument("--out", default=None, help="write CPL CSV here (default: stdout)")
    p_cpl.add_argument("--json", default=None, help="also write coverage JSON here")

    args = parser.parse_args(argv)
    try:
        if args.command == "bom-scrub":
            dataset = bom_scrub.load_sample_dataset(args.dataset) if args.dataset else None
            report = bom_scrub.scrub_bom_file(args.bom, dataset=dataset)
            sys.stdout.write(bom_scrub.render_text(report))
            if args.json:
                _write_json(args.json, report)
        else:
            cpl_text, coverage = cpl_fix.generate_cpl_file(
                args.pcb, offsets_path=args.offsets)
            if args.out:
                Path(args.out).write_text(cpl_text, encoding="utf-8")
            else:
                sys.stdout.write(cpl_text)
            sys.stdout.write(cpl_fix.render_coverage_text(coverage))
            if args.json:
                _write_json(args.json, coverage)
    except (OSError, ValueError, preflight_bridge.BridgeUnavailable) as exc:
        print(f"fabready: usage error: {exc}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
