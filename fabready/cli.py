"""FabReady CLI.

    python -m fabready bom-scrub BOM.csv [--dataset PATH] [--json PATH]
    python -m fabready cpl BOARD.kicad_pcb [--offsets PATH]
                           [--out CPL.csv] [--json PATH]
    python -m fabready outline-snap BOARD.kicad_pcb
                           [--out NEW.kicad_pcb] [--json PATH]

Exit codes follow Preflight's convention: 0 = ran (findings are data,
not failures), 3 = usage error (unreadable input, missing engine,
--out naming the input board). Nothing here makes a network call or
edits a file in place: bom-scrub is report-only, cpl writes only the
new CPL file named by --out (or stdout), and outline-snap without
--out is report-only — with --out it writes the snapped copy only on
a snap verdict, and refuses an --out that names the input board.
"""

import argparse
import json
import sys
from pathlib import Path

from . import preflight_bridge
from .fixes import bom_scrub, cpl_fix, outline_snap


class _Parser(argparse.ArgumentParser):
    """Usage errors exit 3 (Preflight's convention), not argparse's 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"fabready: usage error: {message}", file=sys.stderr)
        raise SystemExit(3)


def _write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")


def _outline_snap(args):
    if args.out and Path(args.out).resolve() == Path(args.pcb).resolve():
        print("fabready: usage error: outline-snap --out must not name "
              "the input board (never edits in place)", file=sys.stderr)
        return 3
    # Bytes in, bytes out: the snapped copy must preserve the input's
    # line endings exactly (CRLF boards stay CRLF) — read_text /
    # write_text would silently translate them (adversarial review M1).
    text = Path(args.pcb).read_bytes().decode("utf-8")
    report = outline_snap.analyze_outline(text)
    written = False
    edited = None
    if args.out and report["verdict"] == "snap":
        try:
            edited = outline_snap.apply(text)
        except outline_snap.AbstainError as exc:
            # Tokens unlocatable / verify failed after a snap
            # verdict: abstain honestly, write nothing.
            report = exc.report or report
            report = {**report, "verdict": "abstain",
                      "reason": exc.reason, "edits": []}
    sys.stdout.write(outline_snap.render_text(report))
    if args.out:
        if edited is not None:
            Path(args.out).write_bytes(edited.encode("utf-8"))
            written = True
        if written:
            print(f"Snapped board written to {args.out} "
                  f"(input {args.pcb} untouched)")
        else:
            print(f"No file written to {args.out} "
                  f"(verdict: {report['verdict']})")
    else:
        print("Report only — no file written "
              "(pass --out NEW.kicad_pcb to write the snapped copy)")
    if args.json:
        _write_json(args.json, {**report,
                                "output": {"path": args.out,
                                           "written": written}})
    return 0


def main(argv=None):
    parser = _Parser(prog="fabready")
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

    p_snap = sub.add_parser(
        "outline-snap",
        help="FIX-2 snap a single small Edge.Cuts outline gap "
             "(report-only without --out)")
    p_snap.add_argument("pcb")
    p_snap.add_argument("--out", default=None,
                        help="write snapped board copy here (snap verdict "
                             "only; must differ from the input board)")
    p_snap.add_argument("--json", default=None, help="also write JSON report here")

    args = parser.parse_args(argv)
    try:
        if args.command == "bom-scrub":
            dataset = bom_scrub.load_sample_dataset(args.dataset) if args.dataset else None
            report = bom_scrub.scrub_bom_file(args.bom, dataset=dataset)
            sys.stdout.write(bom_scrub.render_text(report))
            if args.json:
                _write_json(args.json, report)
        elif args.command == "outline-snap":
            return _outline_snap(args)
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
