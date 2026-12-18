# Tests

Run: `python3 -m unittest discover -s tests -v` (stdlib only).

Suites present (phase 1: FIX-5 report-only + FIX-4 CPL):

- `test_bom_scrub.py` — adversarial BOM (placeholder MPN `TBD`, quantity
  5 vs 1 ref, identical duplicate ref, obsolete SAMPLE part with one
  exact-match alternate, low-stock part), fill-LCSC only with a unique
  supplied mapping, ambiguous candidates (2 exact → flagged, none
  picked), near-match candidate (wrong footprint → never substituted),
  unlabelled dataset refused, `apply()` abstains. Plus Preflight's own
  good/broken sample BOMs.
- `test_cpl_fix.py` — synthetic board fixture (`fixtures/board.kicad_pcb`):
  known offset applied (U1: 90 stored + 90 fixture = 180), unknown
  offsets flagged at 0, polarised LED (D1) and tantalum (C1) with
  unknown offsets flagged and NOT rotated, bottom-side footprint (C1:
  Layer=Bottom, stored rotation passed through), `board_only` /
  `exclude_from_pos_files` footprints excluded and listed, footprint
  with no `(at ...)` skipped and listed. Plus Preflight's good sample
  board (5 footprints, empty bundled table → 0% known, all flagged).
- `test_cli.py` — `python -m fabready bom-scrub|cpl` end-to-end,
  JSON outputs, missing file → exit 3 with no traceback.

Fixtures in `fixtures/`: `bom_adversarial.csv`, `board.kicad_pcb`,
`offsets.json` (test-only offset, labelled as such).

Not yet built (per docs/BENCHMARK.md): the mutated-board corpus
(≥20/board/class) and the full adversarial must-abstain suite for
FIX-1/2/3. Do not claim that coverage yet.
