# Benchmark plan — SkillScan standard

Rule: public, reproducible, our own measured numbers only. No claim
ships that the benchmark does not carry. Benchmark runs *before* the
user test and is re-run at every release.

## Alternatives compared

| System | Shape | What we compare on |
|---|---|---|
| KiCad DRC/ERC alone (kicad-cli) | checker, no fixes | findings found, fixes applied (0 by construction) |
| bennymeg JLCPCB Fabrication Toolkit | generator plugin | CPL correctness, package acceptance |
| Bouni kicad-jlcpcb-tools | generator + live parts | BOM/LCSC assignment accuracy |
| KiBot | CI output pipeline | package completeness in CI |
| KiCad Preflight (our engine) | checker | findings baseline — FabReady must never *lose* a Preflight finding silently |
| Manual (documented human workflow) | — | time from "design done" to "order placed" |

## Corpus

- **Real boards:** the open KiCad corpus Preflight already uses
  (licences recorded in its corpus/SOURCES.md — e.g. esp-rust-board,
  upsy-desky, piantor), plus any board a test user donates with licence
  noted. No board enters the corpus without a recorded licence/source.
- **Mutated boards:** each fix class gets ≥20 injected-fault variants
  per base board (silk shifted over pads, outline endpoints offset by
  0.05/0.1/0.24/0.26/1.0 mm, zones saved unfilled, CPL rotations
  scrambled, BOM rows with dead/Extended LCSC numbers).
- **Adversarial boards (the abstain suite — the important one):**
  intentional edge connectors (copper-to-edge by design), test-point
  silk markers, outline notches and routed slots, polarised parts with
  symmetric footprints, same-package IC grade variants, silk text that
  must not move. Expected behaviour on every one: **flag, do not fix.**
  A single silent wrong fix fails the release, regardless of other scores.

## Metrics (published with method, corpus version, and raw results)

1. **Fix precision** — correct fixes / all fixes attempted, per class.
   Bar to proceed to user test: ≥ 98% on mutated corpus, 100% on the
   adversarial abstain suite.
2. **Fix recall** — injected faults fixed / injected faults, per class
   (abstains on genuinely ambiguous cases count separately, not as misses).
3. **Package acceptance** — packages passing Preflight gerber-mode +
   fab online viewer checks without manual repair.
4. **BOM scrub precision** — substitutions a human reviewer judges
   exact-match / all substitutions. Bar: 100% on corpus; the rule is
   exact-match or abstain, so anything less is a bug.
5. **Time saved** — median minutes, design-done → order-ready,
   FabReady vs manual, measured in the user test (not the lab corpus).
6. **First-pass EQ rate** (user test only, the headline metric):
   boards ordered on a FabReady package that pass fab EQ first time /
   all such boards, vs each user's own previous-board rate if known.

## Honesty rules

- KiCad 9/10 files: benchmarked separately; until they pass the same
  bars, FabReady abstains on them (inherits Preflight's
  KICAD_VERSION_UNTESTED stance).
- Any metric that cannot be measured is reported as "not measured",
  never estimated.
- Results page is built locally first; publishing it is a public-facing
  action → Rakshit's go-ahead.
