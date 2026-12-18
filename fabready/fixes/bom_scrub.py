"""FIX-5 BOM_SCRUB — report-only mode (this phase).

Parses a BOM CSV with KiCad Preflight's own BOM parser (header aliases,
designator-range expansion, whole-number quantity parsing — reused via
``fabready.preflight_bridge``, never reimplemented) and reports, per row:

- missing or placeholder LCSC / MPN
- quantity vs reference-count mismatch
- duplicate references across rows
- out-of-stock / obsolete / low-stock flags — ONLY from a local fixture
  dataset that is explicitly labelled SAMPLE data

No live network calls exist in this module. Live LCSC lookup is a later
phase; every report states ``live_lcsc: unavailable`` with the reason,
and the offline/sample verdict stands (the Preflight online-mode honesty
rule).

Report-only means report-only: nothing in this module writes to a BOM
file. The report separates

- ``would_change`` — edits that *would* be applied in fix mode under the
  exact-match rule of TOP5_FIXES §5 (quantity arithmetic, filling an
  LCSC number from a unique supplied mapping, merging duplicate rows
  that describe the identical part, substituting a part only when a
  candidate matches on every stated attribute), and
- ``flagged`` — everything else. Flagged is the default; a substitution
  with zero or 2+ exact candidates is flagged, never picked.
"""

import json
import re
import unicodedata
from pathlib import Path

from .. import preflight_bridge

DEFAULT_DATASET = Path(__file__).parent.parent / "data" / "sample_parts.json"
LOW_STOCK_THRESHOLD = 50  # same threshold as Preflight's partrisk module
_OBSOLETE = {"obsolete", "eol", "end of life", "discontinued",
             "last time buy", "ltb"}


class ReportOnlyError(RuntimeError):
    """Raised by apply(): FIX-5 has no fix mode in this phase."""


def _norm(text):
    return " ".join((text or "").strip().lower().split())


def _squash(text):
    """Whitespace/case-insensitive comparison key (Preflight's approach)."""
    text = unicodedata.normalize("NFC", text or "").casefold()
    text = text.replace("µ", "μ")
    return re.sub(r"\s+", "", text)


def load_sample_dataset(path=None):
    """Load a fixture dataset. Returns (meta, by_mpn, by_lcsc, alternates).

    The dataset MUST carry a name labelling it as sample data; a dataset
    without one is refused rather than silently trusted.
    """
    path = Path(path) if path else DEFAULT_DATASET
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "sample" not in _norm(data.get("name", "")):
        raise ValueError(
            f"dataset {path}: 'name' must label it as SAMPLE data — "
            "FabReady report-only mode refuses unlabelled part data")
    parts = data.get("parts", [])
    if not isinstance(parts, list) or \
            any(not isinstance(p, dict) for p in parts):
        raise ValueError(
            f"dataset {path}: 'parts' must be a list of part objects")
    alternates_raw = data.get("alternates_by_lcsc", {})
    if not isinstance(alternates_raw, dict):
        raise ValueError(
            f"dataset {path}: 'alternates_by_lcsc' must be an object")
    by_mpn, by_lcsc = {}, {}
    for part in parts:
        if part.get("mpn"):
            by_mpn[_norm(part["mpn"])] = part
        if part.get("lcsc"):
            by_lcsc[_norm(part["lcsc"])] = part
    alternates = {_norm(k): v for k, v in alternates_raw.items()}
    meta = {"name": data.get("name"), "snapshot_date": data.get("snapshot_date"),
            "note": data.get("note"), "path": str(path)}
    return meta, by_mpn, by_lcsc, alternates


def _package_of(footprint):
    """Package token from a KiCad footprint string: the part after the
    last '_' that looks like a package, else the bare name. Used only
    for exact-match comparison against dataset footprints like '0805';
    a row whose package cannot be reduced this way simply never matches
    a dataset footprint exactly, so it is flagged, not substituted."""
    name = (footprint or "").split(":")[-1]
    for token in reversed(name.split("_")):
        if re.fullmatch(r"\d{4}", token):
            return token
    return name


def _exact_match(row, row_part, cand):
    """TOP5_FIXES §5 step 3: candidate must match on ALL of value,
    footprint/package and pin count; tolerance is compared only where
    BOTH sides state it. An attribute the original part's dataset entry
    does not state (e.g. pin count) cannot be verified -> no match."""
    if row_part is None:
        return False, "original part not in dataset: attributes unverifiable"
    if _squash(cand.get("value", "")) != _squash(row.value or row_part.get("value", "")):
        return False, "value differs"
    if _squash(cand.get("footprint", "")) != _squash(_package_of(row.footprint)):
        return False, "footprint/package differs"
    if cand.get("pin_count") is None or row_part.get("pin_count") is None:
        return False, "pin count unstated on one side — never inferred"
    if cand["pin_count"] != row_part["pin_count"]:
        return False, "pin count differs"
    ct, rt = _norm(cand.get("tolerance", "")), _norm(row_part.get("tolerance", ""))
    if ct and rt and ct != rt:
        return False, "tolerance differs"
    if not (cand.get("stock") or 0) > 0:
        return False, "candidate out of stock"
    if _norm(cand.get("status", "")) in _OBSOLETE:
        return False, "candidate obsolete"
    return True, "exact match on value, footprint, pin count" + (
        ", tolerance" if ct and rt else "")


def scrub_bom_text(text, dataset=None, mpn_to_lcsc=None):
    """Build the report-only scrub report for BOM CSV text.

    dataset: (meta, by_mpn, by_lcsc, alternates) from load_sample_dataset,
    or None to use the bundled SAMPLE fixture dataset.
    mpn_to_lcsc: optional {MPN: LCSC} mapping supplied by the caller
    (e.g. from a schematic) used for the 'fill missing LCSC' step; a fill
    is proposed only when the mapping has exactly that one value.
    """
    bom = preflight_bridge.bom_module()
    placeholders = preflight_bridge.placeholder_mpns()
    meta, by_mpn, by_lcsc, alternates = dataset or load_sample_dataset()
    mapping = {_norm(k): v for k, v in (mpn_to_lcsc or {}).items()}
    rows = bom.parse_bom(text)

    row_reports, would_change, flagged = [], [], []
    seen_refs = {}   # ref -> (line_no, row identity key)
    for row in rows:
        rr = {"line": row.line_no, "refs": list(row.refs),
              "qty": row.qty, "qty_raw": row.qty_raw, "value": row.value,
              "footprint": row.footprint, "mpn": row.mpn, "lcsc": row.lcsc,
              "issues": [], "dataset": None}

        def flag(code, msg, _rr=rr):
            _rr["issues"].append({"code": code, "message": msg})
            flagged.append({"line": row.line_no, "refs": list(row.refs),
                            "code": code, "message": msg})

        # duplicate references
        identity = (_squash(row.value), _squash(row.footprint),
                    _squash(row.mpn), _squash(row.lcsc))
        for ref in row.refs:
            if ref in seen_refs:
                first_line, first_identity = seen_refs[ref]
                if first_identity == identity:
                    would_change.append({
                        "type": "merge_duplicate_reference_rows",
                        "line": row.line_no, "refs": [ref],
                        "reason": f"{ref} appears on lines {first_line} and "
                                  f"{row.line_no} describing the identical "
                                  "part — rows would be merged (arithmetic, "
                                  "not judgement)"})
                    rr["issues"].append({"code": "BOM_DUPLICATE_REFERENCE",
                                         "message": f"duplicate of line {first_line}, identical part — merge proposed"})
                else:
                    flag("BOM_DUPLICATE_REFERENCE",
                         f"{ref} already appears on line {first_line} "
                         "describing a different part — flag only, never merged")
            else:
                seen_refs[ref] = (row.line_no, identity)

        if not row.refs:
            if row.qty_raw or row.mpn or row.value or row.lcsc:
                flag("BOM_ROW_WITHOUT_REFERENCES",
                     "row carries quantity/part data but no references")
            row_reports.append(rr)
            continue

        # quantity vs reference count
        if row.qty is None or row.qty != len(row.refs):
            flag("BOM_QUANTITY_MISMATCH",
                 f"quantity {row.qty_raw!r} != {len(row.refs)} reference(s)")
            if row.qty is not None or row.qty_raw:
                would_change.append({
                    "type": "fix_quantity", "line": row.line_no,
                    "refs": list(row.refs), "from": row.qty_raw,
                    "to": len(row.refs),
                    "reason": "quantity set to the reference count (TOP5 §5 step 2)"})

        # missing / placeholder part numbers
        mpn_norm = _norm(row.mpn)
        if row.mpn.strip() and mpn_norm in placeholders:
            flag("BOM_PLACEHOLDER_MPN", f"placeholder MPN {row.mpn!r}")
        elif not row.mpn and not row.lcsc:
            flag("BOM_MISSING_MPN",
                 "no MPN and no LCSC number — part cannot be identified")
        if not row.lcsc:
            if not (row.mpn.strip() and mpn_norm in placeholders) and row.mpn:
                fill = mapping.get(mpn_norm)
                if fill:
                    would_change.append({
                        "type": "fill_lcsc", "line": row.line_no,
                        "refs": list(row.refs), "from": "", "to": fill,
                        "reason": "MPN maps to exactly one LCSC number in "
                                  "the supplied mapping (TOP5 §5 step 1)"})
                else:
                    flag("BOM_MISSING_LCSC",
                         "no LCSC number and no unique supplied MPN->LCSC "
                         "mapping — live scrub unavailable in this phase, "
                         "so nothing is filled in")
            elif not row.mpn:
                flag("BOM_MISSING_LCSC", "no LCSC number (and no MPN to map from)")
        if not row.footprint:
            flag("BOM_MISSING_FOOTPRINT", "no footprint/package on row")

        # sample-dataset risk flags + substitution proposal
        part = by_mpn.get(mpn_norm) or by_lcsc.get(_norm(row.lcsc))
        if part is not None:
            rr["dataset"] = {"matched_by": "mpn" if by_mpn.get(mpn_norm) else "lcsc",
                             "status": part.get("status"),
                             "stock": part.get("stock"),
                             "basic": part.get("basic")}
            status = _norm(part.get("status", ""))
            stock = part.get("stock")
            needs_sub = False
            if status in _OBSOLETE:
                flag("PART_OBSOLETE_SAMPLE", f"SAMPLE dataset: status {status!r}")
                needs_sub = True
            if stock == 0:
                flag("PART_OUT_OF_STOCK_SAMPLE", "SAMPLE dataset: stock 0")
                needs_sub = True
            elif isinstance(stock, int) and 0 < stock < LOW_STOCK_THRESHOLD:
                flag("PART_LOW_STOCK_SAMPLE",
                     f"SAMPLE dataset: stock {stock} < {LOW_STOCK_THRESHOLD}")
            if part.get("basic") is False:
                flag("PART_EXTENDED_SAMPLE",
                     "SAMPLE dataset: Extended part (assembly fee / stock risk at JLCPCB)")
            if needs_sub:
                cands = alternates.get(_norm(part.get("lcsc", "")), [])
                exact = []
                for cand in cands:
                    ok, why = _exact_match(row, part, cand)
                    if ok:
                        exact.append((cand, why))
                if len(exact) == 1:
                    cand, why = exact[0]
                    would_change.append({
                        "type": "substitute_lcsc", "line": row.line_no,
                        "refs": list(row.refs), "from": part.get("lcsc"),
                        "to": cand.get("lcsc"), "reason": why +
                        " (SAMPLE alternate — fix mode not available in "
                        "this phase; proposal only)"})
                elif len(exact) > 1:
                    flag("SUBSTITUTION_AMBIGUOUS",
                         f"{len(exact)} exact-match candidates — options "
                         "presented, none picked (TOP5 §5 abstain)")
                else:
                    flag("SUBSTITUTION_NONE_EXACT",
                         "no candidate matches on all of value, footprint "
                         "and pin count — flag only, never a near-match swap")
        elif row.mpn and mpn_norm not in placeholders:
            rr["dataset"] = {"matched_by": None}
            flag("PART_NOT_IN_SAMPLE_DATA",
                 "MPN absent from the SAMPLE dataset — could not check, "
                 "never a guess about the part")
        row_reports.append(rr)

    return {
        "fix": "FIX-5 BOM_SCRUB", "mode": "report-only",
        "dataset": meta,
        "live_lcsc": {"status": "unavailable",
                      "reason": "live LCSC lookup is a later phase; no "
                                "network calls in report-only mode — the "
                                "sample-dataset verdict above stands"},
        "preflight_engine": preflight_bridge.source_description(),
        "rows": row_reports,
        "would_change": would_change,
        "flagged": flagged,
        "summary": {"rows": len(row_reports),
                    "would_change": len(would_change),
                    "flagged": len(flagged)},
    }


def scrub_bom_file(path, **kwargs):
    return scrub_bom_text(Path(path).read_text(encoding="utf-8"), **kwargs)


def render_text(report):
    lines = [f"FabReady {report['fix']} — REPORT ONLY (no files were changed)",
             f"Dataset: {report['dataset']['name']} "
             f"(snapshot {report['dataset']['snapshot_date']})",
             "Live LCSC: UNAVAILABLE — " + report["live_lcsc"]["reason"],
             ""]
    for rr in report["rows"]:
        label = ", ".join(rr["refs"]) or "(no refs)"
        lines.append(f"line {rr['line']}: {label} — {rr['value'] or '—'} "
                     f"[{rr['footprint'] or '—'}] MPN={rr['mpn'] or '—'} "
                     f"LCSC={rr['lcsc'] or '—'} qty={rr['qty_raw'] or '—'}")
        for issue in rr["issues"]:
            lines.append(f"    {issue['code']}: {issue['message']}")
    lines.append("")
    lines.append(f"Would change (fix-mode proposals, NOT applied): "
                 f"{report['summary']['would_change']}")
    for wc in report["would_change"]:
        lines.append(f"  - {wc['type']} line {wc['line']}: "
                     f"{wc.get('from', '')!r} -> {wc.get('to', '')!r} — {wc['reason']}")
    lines.append(f"Flagged only: {report['summary']['flagged']}")
    return "\n".join(lines) + "\n"


# fixes/__init__ contract -------------------------------------------------
def check(bom_text, **kwargs):
    return scrub_bom_text(bom_text, **kwargs)


def plan(bom_text, **kwargs):
    report = scrub_bom_text(bom_text, **kwargs)
    return report["would_change"]


def apply(*args, **kwargs):
    raise ReportOnlyError(
        "FIX-5 is report-only in this phase: apply() abstains and no "
        "BOM file is ever edited. See the report's would_change list.")
