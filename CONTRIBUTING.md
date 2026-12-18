# Contributing to FabReady

FabReady is MIT, and help is welcome — especially the kind only people
who order real boards can give.

## Most valuable help (no code needed)

- **Test boards** — run FabReady on a board you are about to order and
  report what it got right, wrong, or refused to touch. A board that
  reached a fab is worth more than any synthetic test.
- **CPL offset verifications** — if a footprint's rotation in our table
  (or missing from it) did or didn't match what your fab used, tell us
  the footprint, the fab, and the outcome. Offsets enter the table only
  with a real-order report behind them.
- **Fab rule corrections** — if a fab's published capability differs
  from `fabready/data/fabs/*.json`, link the fab's page.

## Code contributions

- The five fix classes in `docs/TOP5_FIXES.md` are the scope. A fix
  that changes electrical intent will not be merged, however useful —
  that boundary is the product.
- Every fix needs tests, including the case where it must *abstain*.
  Run: `python3 -m unittest discover -s tests`
- Pure Python stdlib only. No new dependencies, no network calls in the
  default path.
- Contributions are licensed under the repo's MIT licence
  (inbound = outbound). The hosted service described in
  `docs/MONETIZATION.md` is a separate, later product and is not part of
  this repository.

## Not in scope for this repo

The hosted agent layer, billing, and the live LCSC/fab-data pipeline
are not built here and are not open for contribution.
