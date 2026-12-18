# FabReady

**Status: local spec + scaffold only — not published, not pushed, no launch.**
**Date: 2026-12-18**

FabReady is the agentic evolution of KiCad Preflight: Preflight *checks*,
FabReady *fixes, packages, and proves* — in a branch, with a human-readable
diff, and a human approving every irreversible step.

The existing `kicad-preflight` CLI stays unchanged as the free MIT engine
underneath. FabReady is a new repo and a new layer: it consumes Preflight
findings, applies only mechanical, reversible fixes, re-runs Preflight +
KiCad DRC (when available) to verify, scrubs the BOM against live LCSC
stock, and emits a validated fab-ready package.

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

## First milestone (prove-or-kill, not a launch)

A GitHub Action / KiCad plugin that auto-fixes the top-5 mechanical DFM
classes in a branch with a human-readable diff, and emits a JLCPCB-ready
package + live LCSC BOM scrub — run by 15–20 real KiCad users on boards
they are about to order. Criteria in `docs/PROVE_OR_KILL.md`.
