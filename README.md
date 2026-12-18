# FabReady

**Status: public repo, early build — no launch, no advertising.**
**Spec + phase 1 landed 2026-12-18.**

FabReady is the agentic evolution of KiCad Preflight: Preflight *checks*,
FabReady *fixes, packages, and proves* — in a branch, with a human-readable
diff, and a human approving every irreversible step.

The existing `kicad-preflight` CLI stays unchanged as the free MIT engine
underneath. FabReady is a new repo and a new layer: it consumes Preflight
findings, applies only mechanical, reversible fixes, re-runs Preflight +
KiCad DRC (when available) to verify, scrubs the BOM, and emits a
validated fab-ready package.

## What works today (phase 1)

- `python -m fabready bom-scrub BOM.csv` — FIX-5 BOM scrub in
  **report-only** mode: missing/placeholder part numbers, quantity vs
  reference-count mismatches, duplicate references, and what *would*
  change under the exact-match rule in `docs/TOP5_FIXES.md`. It writes
  nothing. Stock flags come from a bundled, clearly labelled SAMPLE
  dataset — **live LCSC lookup is not built yet** and every report
  says so.
- `python -m fabready cpl BOARD.kicad_pcb` — FIX-4 CPL generation in
  JLCPCB format, with a coverage report. The rotation-offset table is
  deliberately empty until entries are verified against real orders:
  unknown footprints pass through unrotated and flagged, never guessed.
- 27 tests, stdlib only: `python3 -m unittest discover -s tests`

**Dependency:** FabReady reuses the KiCad Preflight engine for parsing
(it does not reimplement it). Point it at a checkout of
[RakTikoo/kicad-preflight](https://github.com/RakTikoo/kicad-preflight)
with `FABREADY_PREFLIGHT_SRC=/path/to/kicad-preflight`. Without it, the
BOM/CPL commands stop with a clear message saying exactly that — they
never fall back to a home-grown parser. CI checks out the engine the
same way (`.github/workflows/tests.yml`).

Not built yet: FIX-1 silk clip, FIX-2 outline snap, FIX-3 zone refill,
the GitHub Action wiring, the KiCad plugin, and the benchmark corpus
in `docs/BENCHMARK.md`. Nothing here claims that coverage.

## Hard rules

- Never silent edits. Every fix lands in a branch / patch with a diff a
  human can read in under a minute.
- Never change electrical intent. No track moves, no net changes, no
  footprint swaps that alter the circuit. See `docs/TOP5_FIXES.md` —
  anything outside the five mechanical classes is *flagged, not fixed*.
- Abstain beats guess. When a fix cannot be verified, FabReady says so
  and leaves the file untouched (the Preflight honesty rule, carried over).
- The agent never pays, never places an order. It prepares an
  approve-to-order package; the human pays the fab.
- No monetisation, no advertising, no launch while the H-1B gate is on.
  Adoption and waitlist only until after the India move (Feb–Mar 2027).

## Docs

- `SPEC.md` — product spec, workflow, safety boundary
- `docs/TOP5_FIXES.md` — the five fix classes, preconditions, abstains
- `docs/ARCHITECTURE.md` — KiCad plugin + GitHub Action shape
- `docs/BENCHMARK.md` — public benchmark plan (SkillScan standard)
- `docs/PROVE_OR_KILL.md` — the 15–20 user test, kill/prove criteria
- `docs/MONETIZATION.md` — the paid-later plan (designed now, off until after the India move)
- `docs/USER_RAMP.md` — how users actually arrive, from the other repos' lessons
- `CONTRIBUTING.md` — where help is wanted, and what stays out of scope

## First milestone (prove-or-kill, not a launch)

A GitHub Action / KiCad plugin that auto-fixes the top-5 mechanical DFM
classes in a branch with a human-readable diff, and emits a JLCPCB-ready
package + live LCSC BOM scrub — run by 15–20 real KiCad users on boards
they are about to order. Criteria in `docs/PROVE_OR_KILL.md`.
