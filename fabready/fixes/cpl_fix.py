"""FIX-4 CPL_FIX — JLCPCB CPL generation from a .kicad_pcb file.

Footprints are extracted with KiCad Preflight's S-expression parser
(reused via ``fabready.preflight_bridge``), following Preflight's own
.kicad_pcb conventions (project.py parse_pcb): the reference comes from
``(property "Reference" ...)`` with the KiCad 6 ``(fp_text reference
...)`` fallback, the side from the footprint's ``(layer ...)``, and the
position/rotation from its ``(at x y [rot])``.

Rotation offsets come ONLY from the versioned offset table
(``fabready/data/cpl_offsets.json`` by default). An unknown footprint
gets offset 0 and a flag in the coverage report — never a guessed
rotation. Polarised parts with an unknown offset are flagged
explicitly: they are never assumed symmetric.

KiCad stores bottom-side footprints pre-mirrored with board-absolute
pad orientations (Preflight project.py, verified there empirically),
so Mid X / Mid Y and the stored rotation pass through unchanged; the
only change FabReady ever makes to a rotation is adding a *known*
table offset. Layer is reported as Top/Bottom from the footprint's
copper side (F.* -> Top, B.* -> Bottom).

Footprints marked ``board_only`` or ``exclude_from_pos_files`` are not
emitted (they are not placed parts — Preflight's convention); they are
listed in the coverage report's ``excluded`` list so nothing vanishes
silently. Footprints with no reference, or no readable ``(at ...)``,
are likewise listed under ``skipped``, never guessed.
"""

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .. import preflight_bridge

DEFAULT_OFFSETS = Path(__file__).parent.parent / "data" / "cpl_offsets.json"

# Polarisation hints: a footprint/value matching any of these is treated
# as polarised for flagging purposes. This only ever *adds* a warning;
# it never changes a rotation.
_POLARISED_PATTERNS = [re.compile(p, re.I) for p in (
    r"\bLED\b", r"LED_", r"_LED", r"Diode", r"\bCP_", r"Elec", r"Tantalum",
    r"Polar", r"BAT", r"Battery",
)]
_POLARISED_REF_PREFIXES = ("D",)  # diodes / LEDs in standard annotation


@dataclass
class FootprintPos:
    ref: str
    name: str          # full "Library:Footprint" string
    value: str
    x: float
    y: float
    rotation: float    # stored, board-absolute (degrees)
    layer: str         # "Top" | "Bottom"
    pad_count: int = 0

    @property
    def polarised(self):
        if any(p.search(self.name) or p.search(self.value or "")
               for p in _POLARISED_PATTERNS):
            return True
        return self.ref[:1] in _POLARISED_REF_PREFIXES and \
            self.ref[1:2].isdigit()


def load_offsets(path=None):
    """Load the rotation-offset table. Returns {footprint_name: offset_deg}.

    Entries may be a bare number or an object with ``offset_deg`` (and a
    ``source``, which the spec requires for real entries — a missing
    source is tolerated here only so test fixtures stay small, and is
    surfaced in the coverage report as ``entries_without_source``).
    Keys are matched first on the full "Library:Footprint" name, then on
    the bare footprint name after the colon.
    """
    path = Path(path) if path else DEFAULT_OFFSETS
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data.get("entries", {})
    offsets, sourceless = {}, []
    for name, entry in entries.items():
        if isinstance(entry, (int, float)):
            offsets[name] = float(entry)
            sourceless.append(name)
        elif isinstance(entry, dict) and isinstance(entry.get("offset_deg"), (int, float)):
            offsets[name] = float(entry["offset_deg"])
            if not entry.get("source"):
                sourceless.append(name)
        else:
            raise ValueError(f"cpl_offsets entry {name!r} has no numeric offset_deg")
    return offsets, {"path": str(path), "version": data.get("version"),
                     "entries_without_source": sourceless}


def _properties(sexpr, node):
    props = {}
    for prop in sexpr.children(node, "property"):
        if len(prop) >= 3 and isinstance(prop[1], str):
            props[prop[1]] = prop[2] if isinstance(prop[2], str) else ""
    return props


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_pcb_footprints(text):
    """Extract placed footprints from .kicad_pcb text.

    Returns (footprints, excluded, skipped): FootprintPos list,
    [{ref, name, reason}] for board_only / exclude_from_pos_files, and
    [{name, reason}] for no-reference / no-position footprints.
    """
    sexpr = preflight_bridge.sexpr_module()
    forms = sexpr.parse(text)
    root = next((f for f in forms if sexpr.head(f) == "kicad_pcb"), None)
    if root is None:
        raise ValueError("no (kicad_pcb ...) root form")
    footprints, excluded, skipped = [], [], []
    for node in sexpr.children(root, "footprint"):
        name = node[1] if len(node) >= 2 and isinstance(node[1], str) else ""
        props = _properties(sexpr, node)
        ref = props.get("Reference", "").strip()
        value = props.get("Value", "")
        for fp_text in sexpr.children(node, "fp_text"):
            if len(fp_text) >= 3 and isinstance(fp_text[2], str):
                if fp_text[1] == "reference" and not ref:
                    ref = fp_text[2].strip()
                elif fp_text[1] == "value" and not value:
                    value = fp_text[2]
        if not ref:
            skipped.append({"name": name, "reason": "no Reference property"})
            continue
        at_node = sexpr.child(node, "at")
        vals = [a for a in at_node[1:] if not isinstance(a, list)] if at_node else []
        x = _num(vals[0]) if len(vals) >= 1 else None
        y = _num(vals[1]) if len(vals) >= 2 else None
        if x is None or y is None:
            skipped.append({"name": name, "ref": ref,
                            "reason": "no readable (at x y ...) position"})
            continue
        rotation = _num(vals[2]) if len(vals) >= 3 else 0.0
        layer_node = sexpr.child(node, "layer")
        fp_layer = layer_node[1] if layer_node is not None and len(layer_node) >= 2 \
            and isinstance(layer_node[1], str) else ""
        attr = sexpr.child(node, "attr")
        attr_tokens = {a for a in attr[1:] if isinstance(a, str)} if attr else set()
        if "board_only" in attr_tokens:
            excluded.append({"ref": ref, "name": name, "reason": "board_only"})
            continue
        if "exclude_from_pos_files" in attr_tokens:
            excluded.append({"ref": ref, "name": name,
                             "reason": "exclude_from_pos_files"})
            continue
        footprints.append(FootprintPos(
            ref=ref, name=name, value=value, x=x, y=y,
            rotation=rotation if rotation is not None else 0.0,
            layer="Bottom" if fp_layer.lower().startswith("b.") else "Top",
            pad_count=sum(1 for _ in sexpr.children(node, "pad"))))
    return footprints, excluded, skipped


def _offset_for(fp, offsets):
    if fp.name in offsets:
        return offsets[fp.name], fp.name
    bare = fp.name.split(":")[-1]
    if bare in offsets:
        return offsets[bare], bare
    return None, None


def generate_cpl(text, offsets_path=None, offsets=None):
    """Generate a JLCPCB CPL from .kicad_pcb text.

    Returns (cpl_csv_text, coverage_dict). Rotation in the CPL is the
    stored rotation plus the table offset (mod 360) when the footprint
    is in the table; otherwise the stored rotation, unchanged, with the
    footprint flagged in coverage['flagged_unknowns'].
    """
    if offsets is None:
        offsets, table_meta = load_offsets(offsets_path)
    else:
        table_meta = {"path": None, "version": None, "entries_without_source": []}
    footprints, excluded, skipped = parse_pcb_footprints(text)

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    rows, flagged = [], []
    known = 0
    for fp in sorted(footprints, key=lambda f: f.ref):
        offset, matched_key = _offset_for(fp, offsets)
        if offset is None:
            applied, is_known = 0.0, False
            flagged.append({
                "ref": fp.ref, "footprint": fp.name, "polarised": fp.polarised,
                "reason": ("polarised part with unknown offset — flagged, "
                           "NOT rotated and never assumed symmetric"
                           if fp.polarised else
                           "footprint not in offset table — offset 0, flagged")})
        else:
            applied, is_known = offset, True
            known += 1
        rotation = (fp.rotation + applied) % 360.0
        # Not %g: that rounds to 6 significant digits and would emit a
        # stored 359.999999 as "360" (adversarial review Minor-1).
        rotation_text = f"{rotation:.6f}".rstrip("0").rstrip(".")
        writer.writerow([fp.ref, f"{fp.x:.4f}", f"{fp.y:.4f}", fp.layer,
                         rotation_text])
        rows.append({"ref": fp.ref, "footprint": fp.name, "value": fp.value,
                     "mid_x": fp.x, "mid_y": fp.y, "layer": fp.layer,
                     "stored_rotation": fp.rotation, "offset_applied": applied,
                     "offset_known": is_known, "offset_key": matched_key,
                     "rotation": rotation, "polarised": fp.polarised,
                     "pad_count": fp.pad_count})
    total = len(rows)
    seen_refs, duplicate_refs = set(), []
    for r in rows:
        if r["ref"] in seen_refs and r["ref"] not in duplicate_refs:
            duplicate_refs.append(r["ref"])
        seen_refs.add(r["ref"])
    coverage = {
        "fix": "FIX-4 CPL_FIX", "fab": "jlcpcb",
        "offset_table": table_meta,
        "footprints_emitted": total,
        "with_known_offset": known,
        "unknown_offset": total - known,
        "known_offset_pct": round(100.0 * known / total, 1) if total else 0.0,
        "flagged_unknowns": flagged,
        "duplicate_refs": duplicate_refs,
        "excluded": excluded, "skipped": skipped,
        "rows": rows,
    }
    return out.getvalue(), coverage


def generate_cpl_file(pcb_path, **kwargs):
    return generate_cpl(Path(pcb_path).read_text(encoding="utf-8"), **kwargs)


def render_coverage_text(coverage):
    lines = [f"FabReady {coverage['fix']} — CPL coverage (fab: {coverage['fab']})",
             f"Footprints emitted: {coverage['footprints_emitted']}",
             f"Known rotation offsets: {coverage['with_known_offset']} "
             f"({coverage['known_offset_pct']}%)",
             f"Unknown (offset 0, flagged, never guessed): "
             f"{coverage['unknown_offset']}"]
    for f in coverage["flagged_unknowns"]:
        lines.append(f"  FLAG {f['ref']} [{f['footprint']}]"
                     f"{' POLARISED' if f['polarised'] else ''}: {f['reason']}")
    for d in coverage.get("duplicate_refs", []):
        lines.append(f"  DUPLICATE {d}: designator appears more than once "
                     f"on the board — CPL rows emitted as-is, board needs "
                     f"fixing in KiCad")
    for e in coverage["excluded"]:
        lines.append(f"  EXCLUDED {e['ref']} [{e['name']}]: {e['reason']}")
    for s in coverage["skipped"]:
        lines.append(f"  SKIPPED [{s['name']}]: {s['reason']}")
    return "\n".join(lines) + "\n"


# fixes/__init__ contract -------------------------------------------------
def check(pcb_text, **kwargs):
    _, coverage = generate_cpl(pcb_text, **kwargs)
    return coverage


def plan(pcb_text, **kwargs):
    _, coverage = generate_cpl(pcb_text, **kwargs)
    return [r for r in coverage["rows"] if r["offset_known"]]


def apply(pcb_text, plan_rows=None, **kwargs):
    """Generation IS the fix for CPL: returns the generated CPL text.
    (No board file is edited — the CPL is a new output file.)"""
    cpl_text, _ = generate_cpl(pcb_text, **kwargs)
    return cpl_text
