"""FIX-2 OUTLINE_SNAP — board-outline endpoint snapping (v1).

Answers BOARD_OUTLINE_OPEN where the Edge.Cuts chain fails to close only
because two endpoints miss each other by a small gap (docs/TOP5_FIXES.md
FIX-2): both endpoints move to their midpoint, nothing else is touched.

Conservative v1 scope — abstain beats guess:

- Only root-level ``gr_line`` items on Edge.Cuts are modelled (the same
  root-level outline items Preflight counts). If ANY other root-level
  Edge.Cuts item type is present (``gr_arc`` / ``gr_circle`` /
  ``gr_rect`` / ``gr_poly`` / ``gr_text`` / ...), the whole board is
  flagged unmodelled and nothing is written — v1 never snaps around
  geometry it does not model. No Edge.Cuts items at all is a missing
  outline, which is not this fix: flag only.
- Endpoints chain within Preflight's 0.01 mm chaining tolerance
  (geometry.CHAIN_TOLERANCE). A snap is planned only for exactly one
  open chain forming a single loop with exactly ONE gap: two unmatched
  (degree-1) endpoints, every other vertex degree 2, one connected
  component, gap > 0.01 mm and <= 0.25 mm.
- The snapped polygon must not self-intersect, must not gain a
  degenerate/zero-length segment, and its shoelace area must change by
  < 0.1% versus the straight-closed original (the chain closed by a
  straight segment across the gap).
- Already-closed single loop -> clean no-op report, nothing written.
- Abstain (flag only, write nothing) on: gap > 0.25 mm, multiple
  disjoint chains/loops or multiple gaps (notch/slot/cutout
  candidates), branching vertices (degree > 2), area change >= 0.1%,
  self-intersection after snap, degenerate segments, and unreadable
  coordinates. Those are design intent or unmodelled geometry, not
  typos.

``apply()`` returns edited board TEXT, never edits in place. The edit
is a targeted textual replacement of the two endpoint coordinate
tokens in the identified ``gr_line`` occurrences — the rest of the
file is preserved byte-for-byte. Parsing and all geometry decisions
come from Preflight's S-expression parser (via
``fabready.preflight_bridge``); the text scan in ``apply()`` only
locates the exact tokens to replace and verifies them against the
parsed values. If the tokens cannot be located unambiguously,
``apply()`` abstains rather than reserialising the file.
"""

import math
import re
from dataclasses import dataclass
from pathlib import Path

from .. import preflight_bridge

CHAIN_TOLERANCE_MM = 0.01    # Preflight geometry.CHAIN_TOLERANCE
MAX_GAP_MM = 0.25            # TOP5_FIXES FIX-2 precondition
MAX_AREA_CHANGE_PCT = 0.1    # TOP5_FIXES FIX-2 verify bound (strictly <)


class AbstainError(RuntimeError):
    """Raised by apply() when the verdict is not a snap (or the exact
    coordinate tokens cannot be located unambiguously). Carries the
    report dict so callers can show the reason."""

    def __init__(self, reason, report=None):
        super().__init__(reason)
        self.reason = reason
        self.report = report


@dataclass
class Abstain:
    """plan() result when no snap is planned (fixes/__init__ contract)."""
    reason: str
    report: dict


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _layer_of(sexpr, node):
    layer = sexpr.child(node, "layer")
    if layer is not None and len(layer) >= 2 and isinstance(layer[1], str):
        return layer[1]
    return ""


def _point_of(sexpr, node, name):
    """(x, y) from a single (start x y)/(end x y) child, else None.

    Zero or multiple children with that head, or non-numeric
    coordinates, are unreadable — never guessed."""
    pts = list(sexpr.children(node, name))
    if len(pts) != 1 or len(pts[0]) < 3:
        return None
    x, y = _num(pts[0][1]), _num(pts[0][2])
    if x is None or y is None or not (math.isfinite(x) and math.isfinite(y)):
        return None
    return (x, y)


def _parse_outline(text):
    """Root-level Edge.Cuts items from .kicad_pcb text.

    Returns (segments, unmodelled, root_gr_line_count) where segments is
    a list of dicts {start, end, root_gr_line_index} for readable
    gr_line items (start/end None when unreadable), and unmodelled is a
    list of non-gr_line Edge.Cuts item type names in file order.
    Raises ValueError when there is no (kicad_pcb ...) root form.
    """
    sexpr = preflight_bridge.sexpr_module()
    forms = sexpr.parse(text)
    root = next((f for f in forms if sexpr.head(f) == "kicad_pcb"), None)
    if root is None:
        raise ValueError("no (kicad_pcb ...) root form")
    segments, unmodelled = [], []
    root_gr_line_index = -1
    for node in root[1:]:
        head = sexpr.head(node)
        if head is None:
            continue
        is_gr_line = head == "gr_line"
        if is_gr_line:
            root_gr_line_index += 1
        if _layer_of(sexpr, node).lower() != "edge.cuts":
            continue
        if not is_gr_line:
            unmodelled.append(head)
            continue
        segments.append({
            "start": _point_of(sexpr, node, "start"),
            "end": _point_of(sexpr, node, "end"),
            "root_gr_line_index": root_gr_line_index,
        })
    return segments, unmodelled, root_gr_line_index + 1


def _cluster_endpoints(segments):
    """Union-find clustering of segment endpoints within the chaining
    tolerance. Returns (cluster_of, clusters): cluster_of maps
    (segment_index, 'start'|'end') -> cluster id; clusters maps id ->
    [(segment_index, which, point), ...]. Cluster degree is the member
    count (each member is one segment-end incidence)."""
    ends = []
    for i, seg in enumerate(segments):
        ends.append((i, "start", seg["start"]))
        ends.append((i, "end", seg["end"]))
    parent = list(range(len(ends)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a in range(len(ends)):
        for b in range(a + 1, len(ends)):
            if _dist(ends[a][2], ends[b][2]) <= CHAIN_TOLERANCE_MM:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[ra] = rb
    clusters = {}
    cluster_of = {}
    for idx, (seg_i, which, point) in enumerate(ends):
        cid = find(idx)
        clusters.setdefault(cid, []).append((seg_i, which, point))
        cluster_of[(seg_i, which)] = cid
    return cluster_of, clusters


def _components(segments, cluster_of):
    """Connected components of segments linked by shared clusters."""
    parent = list(range(len(segments)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    by_cluster = {}
    for (seg_i, _which), cid in cluster_of.items():
        by_cluster.setdefault(cid, []).append(seg_i)
    for members in by_cluster.values():
        for other in members[1:]:
            ra, rb = find(members[0]), find(other)
            if ra != rb:
                parent[ra] = rb
    comps = {}
    for i in range(len(segments)):
        comps.setdefault(find(i), []).append(i)
    return list(comps.values())


def _cluster_point(members):
    """Representative vertex point: centroid of clustered endpoints
    (they agree within the chaining tolerance)."""
    n = len(members)
    return (sum(p[0] for _i, _w, p in members) / n,
            sum(p[1] for _i, _w, p in members) / n)


def _walk_chain(segments, cluster_of, clusters, start_cluster):
    """Ordered vertex points walking the single chain/loop from
    start_cluster, plus the (segment, which) endpoint incidences at the
    two ends of the walk. Caller has already verified degrees <= 2 and
    a single component, so the walk is unambiguous.

    Returns (points, end_incidences) where points are representative
    cluster points in walk order (for an open chain: gap end ... gap
    end; for a closed loop: each vertex once), and end_incidences is
    [(seg, which), (seg, which)] for the two degree-1 ends, or None
    for a closed loop."""
    adjacency = {cid: [] for cid in clusters}
    for i, _seg in enumerate(segments):
        c_start = cluster_of[(i, "start")]
        c_end = cluster_of[(i, "end")]
        adjacency[c_start].append((i, "start", c_end))
        adjacency[c_end].append((i, "end", c_start))

    points = [_cluster_point(clusters[start_cluster])]
    end_incidences = []
    if len(clusters[start_cluster]) == 1:
        seg_i, which, _p = clusters[start_cluster][0]
        end_incidences.append((seg_i, which))
    prev_segment = None
    current = start_cluster
    while True:
        nxt = [(seg_i, which, other)
               for seg_i, which, other in adjacency[current]
               if seg_i != prev_segment]
        if not nxt:
            break
        seg_i, _which, other = nxt[0]
        prev_segment = seg_i
        if other == start_cluster:
            break  # closed loop: back at the start vertex
        points.append(_cluster_point(clusters[other]))
        current = other
        if len(clusters[current]) == 1:
            seg_j, which_j, _p = clusters[current][0]
            end_incidences.append((seg_j, which_j))
            break
    return points, (end_incidences if len(end_incidences) == 2 else None)


def _shoelace_area(points):
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a, b, p):
    return (min(a[0], b[0]) - 1e-12 <= p[0] <= max(a[0], b[0]) + 1e-12
            and min(a[1], b[1]) - 1e-12 <= p[1] <= max(a[1], b[1]) + 1e-12)


def _segments_intersect(p1, p2, p3, p4):
    """True if segments p1p2 and p3p4 cross or touch (incl. collinear
    overlap)."""
    d1 = _orient(p3, p4, p1)
    d2 = _orient(p3, p4, p2)
    d3 = _orient(p1, p2, p3)
    d4 = _orient(p1, p2, p4)
    eps = 1e-12
    if ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and \
            ((d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps)):
        return True
    return ((abs(d1) <= eps and _on_segment(p3, p4, p1))
            or (abs(d2) <= eps and _on_segment(p3, p4, p2))
            or (abs(d3) <= eps and _on_segment(p1, p2, p3))
            or (abs(d4) <= eps and _on_segment(p1, p2, p4)))


def _self_intersects(points):
    """True if the closed polygon through points self-intersects.
    Non-adjacent edges must not cross or touch; adjacent edges sharing
    only their common vertex are fine."""
    n = len(points)
    edges = [(points[i], points[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue  # adjacent edges share a vertex by construction
            if _segments_intersect(*edges[i], *edges[j]):
                return True
    return False


def _base_report(segments, unmodelled):
    return {
        "fix": "FIX-2 OUTLINE_SNAP",
        "verdict": "abstain",
        "reason": "",
        "edge_cuts_items": len(segments) + len(unmodelled),
        "gr_line_items": len(segments),
        "unmodelled_items": list(unmodelled),
        "gap_mm": None,
        "endpoints": None,
        "midpoint": None,
        "area_before_mm2": None,
        "area_after_mm2": None,
        "area_change_pct": None,
        "edits": [],
        "tolerances": {
            "chain_tolerance_mm": CHAIN_TOLERANCE_MM,
            "max_gap_mm": MAX_GAP_MM,
            "max_area_change_pct": MAX_AREA_CHANGE_PCT,
        },
        "preflight_engine": preflight_bridge.source_description(),
    }


def _abstain(report, reason):
    report["verdict"] = "abstain"
    report["reason"] = reason
    report["edits"] = []
    return report


def analyze_outline(text):
    """Analyse .kicad_pcb text; return the report dict.

    verdict is 'snap' (one gap, all guards pass, edits planned),
    'already_closed' (single closed loop, no-op), or 'abstain' with a
    reason. Nothing is written here."""
    segments, unmodelled, _root_gr_lines = _parse_outline(text)
    report = _base_report(segments, unmodelled)

    if report["edge_cuts_items"] == 0:
        return _abstain(report,
                        "no Edge.Cuts items — missing outline is not "
                        "this fix; flag only, nothing written")
    if unmodelled:
        kinds = ", ".join(sorted(set(unmodelled)))
        return _abstain(report,
                        f"unmodelled Edge.Cuts item type(s) present "
                        f"({kinds}) — v1 models root-level gr_line only; "
                        f"flag only, nothing written")
    unreadable = [i for i, s in enumerate(segments)
                  if s["start"] is None or s["end"] is None]
    if unreadable:
        return _abstain(report,
                        f"unreadable coordinates on Edge.Cuts gr_line "
                        f"item(s) {unreadable} — flag only, nothing written")
    degenerate = [i for i, s in enumerate(segments)
                  if _dist(s["start"], s["end"]) <= CHAIN_TOLERANCE_MM]
    if degenerate:
        return _abstain(report,
                        f"degenerate/zero-length Edge.Cuts segment(s) "
                        f"{degenerate} (length <= {CHAIN_TOLERANCE_MM} mm "
                        f"chaining tolerance) — flag only, nothing written")
    if len(segments) < 3:
        return _abstain(report,
                        f"only {len(segments)} Edge.Cuts segment(s) — "
                        f"cannot form a loop; flag only, nothing written")

    cluster_of, clusters = _cluster_endpoints(segments)
    degrees = {cid: len(members) for cid, members in clusters.items()}
    branching = sorted(cid for cid, d in degrees.items() if d > 2)
    if branching:
        pts = "; ".join(
            f"({_cluster_point(clusters[cid])[0]:.3f}, "
            f"{_cluster_point(clusters[cid])[1]:.3f}) degree {degrees[cid]}"
            for cid in branching)
        return _abstain(report,
                        f"branching outline vertex/vertices ({pts}) — "
                        f"not a single loop; flag only, nothing written")
    components = _components(segments, cluster_of)
    if len(components) > 1:
        return _abstain(report,
                        f"{len(components)} disjoint Edge.Cuts chains/loops "
                        f"— notch/slot/cutout candidates are design "
                        f"intent, not typos; flag only, nothing written")
    open_ends = [cid for cid, d in degrees.items() if d == 1]
    if len(open_ends) not in (0, 2):
        return _abstain(report,
                        f"{len(open_ends)} unmatched outline endpoint(s) "
                        f"— multiple gaps are design intent, not a "
                        f"single typo; flag only, nothing written")

    if not open_ends:
        points, _ends = _walk_chain(segments, cluster_of, clusters,
                                     next(iter(clusters)))
        if len(points) != len(segments):
            return _abstain(report,
                            "closed chain walk did not visit every "
                            "segment — flag only, nothing written")
        area = _shoelace_area(points)
        report["area_before_mm2"] = area
        report["area_after_mm2"] = area
        report["area_change_pct"] = 0.0
        if area <= 0.0:
            return _abstain(report,
                            "closed outline encloses zero area — "
                            "degenerate; flag only, nothing written")
        if _self_intersects(points):
            return _abstain(report,
                            "outline is closed but self-intersecting — "
                            "flag only, nothing written")
        report["verdict"] = "already_closed"
        report["reason"] = ("outline already closes within the "
                            f"{CHAIN_TOLERANCE_MM} mm chaining tolerance "
                            "— clean no-op, nothing written")
        return report

    # Exactly one gap: two degree-1 ends on a single chain.
    points, end_incidences = _walk_chain(segments, cluster_of, clusters,
                                         open_ends[0])
    if end_incidences is None or len(points) != len(segments) + 1:
        return _abstain(report,
                        "open chain walk did not visit every segment — "
                        "flag only, nothing written")
    # Exact endpoint coordinates (degree-1 clusters hold one endpoint).
    exact_ends = [segments[seg_i][which] for seg_i, which in end_incidences]
    # Walk points use cluster centroids; pin the two ends to the exact
    # endpoint coordinates so gap/midpoint/area are exact.
    points[0], points[-1] = exact_ends[0], exact_ends[1]
    gap = _dist(exact_ends[0], exact_ends[1])
    midpoint = ((exact_ends[0][0] + exact_ends[1][0]) / 2.0,
                (exact_ends[0][1] + exact_ends[1][1]) / 2.0)
    report["gap_mm"] = gap
    report["endpoints"] = [list(exact_ends[0]), list(exact_ends[1])]
    report["midpoint"] = list(midpoint)

    if gap > MAX_GAP_MM:
        return _abstain(report,
                        f"gap {gap:.3f} mm > {MAX_GAP_MM} mm maximum — "
                        f"design intent, not a typo; flag only, "
                        f"nothing written")
    if gap <= CHAIN_TOLERANCE_MM:
        # Unreachable in practice (such ends cluster together), but
        # never snap inside the chaining tolerance.
        report["verdict"] = "already_closed"
        report["reason"] = ("gap within the chaining tolerance — "
                            "outline already closes; clean no-op, "
                            "nothing written")
        return report

    area_before = _shoelace_area(points)  # straight-closed original
    snapped_points = [midpoint] + points[1:-1]
    area_after = _shoelace_area(snapped_points)
    report["area_before_mm2"] = area_before
    report["area_after_mm2"] = area_after
    if area_before <= 0.0:
        return _abstain(report,
                        "straight-closed outline encloses zero area — "
                        "degenerate; flag only, nothing written")
    change_pct = abs(area_after - area_before) / area_before * 100.0
    report["area_change_pct"] = change_pct

    snapped_edges = [(snapped_points[i],
                      snapped_points[(i + 1) % len(snapped_points)])
                     for i in range(len(snapped_points))]
    if any(_dist(a, b) <= 1e-12 for a, b in snapped_edges):
        return _abstain(report,
                        "snap would create a degenerate/zero-length "
                        "segment — flag only, nothing written")
    if _self_intersects(snapped_points):
        return _abstain(report,
                        "snapped outline would self-intersect — flag "
                        "only, nothing written")
    if change_pct >= MAX_AREA_CHANGE_PCT:
        return _abstain(report,
                        f"area change {change_pct:.4f}% >= "
                        f"{MAX_AREA_CHANGE_PCT}% limit — flag only, "
                        f"nothing written")

    report["verdict"] = "snap"
    report["reason"] = (f"single {gap:.3f} mm gap (<= {MAX_GAP_MM} mm), "
                        f"area change {change_pct:.4f}% < "
                        f"{MAX_AREA_CHANGE_PCT}%, no self-intersection — "
                        f"snap both endpoints to the midpoint")
    report["edits"] = [{
        "segment_index": seg_i,
        "root_gr_line_index": segments[seg_i]["root_gr_line_index"],
        "which": which,
        "from": list(segments[seg_i][which]),
        "to": list(midpoint),
    } for seg_i, which in end_incidences]
    return report


def analyze_outline_file(path):
    return analyze_outline(Path(path).read_bytes().decode("utf-8"))


# --- apply(): targeted textual replacement -----------------------------

def _root_gr_line_spans(text):
    """(start, end) char spans of root-level (gr_line ...) forms, in
    file order, or None if the text shape is not the expected single
    (kicad_pcb ...) root. Token location only — all parsing decisions
    come from Preflight's parser; this exists so apply() can replace
    exact coordinate tokens and preserve the rest byte-for-byte."""
    spans = []
    depth = 0
    i, n = 0, len(text)
    root_seen = False
    current_span_start = None
    while i < n:
        ch = text[i]
        if ch == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 1
                i += 1
            i += 1
            continue
        if ch == "(":
            # Read the head atom of this form.
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            k = j
            while k < n and text[k] not in ' \t\r\n()"':
                k += 1
            head = text[j:k]
            if depth == 0:
                if root_seen or head != "kicad_pcb":
                    return None
                root_seen = True
            elif depth == 1 and head == "gr_line":
                if current_span_start is not None:
                    return None
                current_span_start = i
            depth += 1
            i += 1
            continue
        if ch == ")":
            depth -= 1
            if depth < 0:
                return None
            if depth == 1 and current_span_start is not None:
                spans.append((current_span_start, i + 1))
                current_span_start = None
            i += 1
            continue
        i += 1
    if depth != 0 or not root_seen or current_span_start is not None:
        return None
    return spans


_COORD_RE = r'"?[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"?'


def _format_coord(value):
    """Plain decimal, up to 10 places (sub-nanometre), no exponent —
    the form KiCad itself writes."""
    text = f"{value:.10f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _replace_endpoint_token(text, span, which, expected, midpoint, report):
    """Replace the x/y tokens of the single (which x y) form inside
    text[span], verifying the tokens parse to the expected parsed
    values. Returns new text, or raises AbstainError."""
    start, end = span
    segment_text = text[start:end]
    pattern = re.compile(
        r"\(\s*" + which + r"\s+(" + _COORD_RE + r")\s+(" + _COORD_RE + r")\s*\)")
    matches = list(pattern.finditer(segment_text))
    if len(matches) != 1:
        raise AbstainError(
            f"cannot locate exactly one ({which} x y) token in the "
            f"identified gr_line occurrence ({len(matches)} found) — "
            f"abstaining rather than reserialising the file", report)
    match = matches[0]
    found = (_num(match.group(1).strip('"')), _num(match.group(2).strip('"')))
    if found != expected:
        raise AbstainError(
            f"({which} ...) tokens {found} do not match the parsed "
            f"endpoint {expected} — abstaining rather than guessing "
            f"which occurrence to edit", report)
    # Replace y first so the x span stays valid.
    new_segment = (segment_text[:match.start(2)]
                   + _format_coord(midpoint[1])
                   + segment_text[match.end(2):])
    new_segment = (new_segment[:match.start(1)]
                   + _format_coord(midpoint[0])
                   + new_segment[match.end(1):])
    return text[:start] + new_segment + text[end:]


def apply(text, planned=None):
    """Return edited board text with the gap snapped to the midpoint.

    Never edits in place. Raises AbstainError (carrying the report)
    when the verdict is not 'snap', when a supplied plan is an
    Abstain, or when the exact coordinate tokens cannot be located
    unambiguously. The result is verified by re-analysis: it must
    read as already_closed, or the edit is refused."""
    if isinstance(planned, Abstain):
        raise AbstainError(planned.reason, planned.report)
    report = analyze_outline(text)
    if report["verdict"] != "snap":
        raise AbstainError(report["reason"], report)
    _segments, _unmodelled, root_gr_lines = _parse_outline(text)
    spans = _root_gr_line_spans(text)
    if spans is None or len(spans) != root_gr_lines:
        raise AbstainError(
            "cannot locate the root-level gr_line occurrences "
            "unambiguously in the file text — abstaining rather than "
            "reserialising the file", report)
    midpoint = tuple(report["midpoint"])
    # Edit the later occurrence first so earlier spans stay valid.
    edited = text
    for edit in sorted(report["edits"],
                       key=lambda e: spans[e["root_gr_line_index"]][0],
                       reverse=True):
        span = spans[edit["root_gr_line_index"]]
        edited = _replace_endpoint_token(
            edited, span, edit["which"], tuple(edit["from"]),
            midpoint, report)
    if not verify(text, edited):
        raise AbstainError(
            "edited board did not verify as a closed outline — "
            "refusing the edit, nothing written", report)
    return edited


def verify(before, after):
    """True iff `before` planned a snap and `after` now reads as a
    single already-closed loop with the same segment count."""
    try:
        before_report = analyze_outline(before)
        after_report = analyze_outline(after)
    except ValueError:
        return False
    return (before_report["verdict"] == "snap"
            and after_report["verdict"] == "already_closed"
            and after_report["gr_line_items"]
            == before_report["gr_line_items"])


def render_text(report):
    lines = [f"FabReady {report['fix']} — board-outline endpoint snapping (v1)",
             f"Edge.Cuts items: {report['edge_cuts_items']} "
             f"(gr_line: {report['gr_line_items']}"
             + (f", unmodelled: {', '.join(report['unmodelled_items'])}"
                if report["unmodelled_items"] else "")
             + ")"]
    if report["gap_mm"] is not None:
        (x1, y1), (x2, y2) = report["endpoints"]
        mx, my = report["midpoint"]
        lines.append(f"Gap: {report['gap_mm']:.3f} mm between "
                     f"({x1:.3f}, {y1:.3f}) and ({x2:.3f}, {y2:.3f}); "
                     f"midpoint ({mx:.3f}, {my:.3f})")
    if report["area_before_mm2"] is not None:
        lines.append(f"Area: {report['area_before_mm2']:.3f} mm^2 before "
                     f"(straight-closed) -> "
                     f"{report['area_after_mm2']:.3f} mm^2 after snap "
                     f"({report['area_change_pct']:.4f}% change, "
                     f"limit < {MAX_AREA_CHANGE_PCT}%)")
    verdict = {"snap": "SNAP", "already_closed": "ALREADY CLOSED (no-op)",
               "abstain": "ABSTAIN (flag only)"}[report["verdict"]]
    lines.append(f"Verdict: {verdict} — {report['reason']}")
    for edit in report["edits"]:
        lines.append(f"  edit gr_line #{edit['segment_index']} "
                     f"({edit['which']} {edit['from'][0]:g} "
                     f"{edit['from'][1]:g}) -> ({edit['to'][0]:g} "
                     f"{edit['to'][1]:g})")
    return "\n".join(lines) + "\n"


# fixes/__init__ contract -------------------------------------------------
def check(board_text):
    return analyze_outline(board_text)


def plan(board_text):
    report = analyze_outline(board_text)
    if report["verdict"] == "snap":
        return report["edits"]
    return Abstain(report["reason"], report)
