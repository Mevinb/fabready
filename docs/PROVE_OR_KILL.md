# Prove-or-kill test — FabReady (from the 2026-12-18 research)

## The test

Ship the thinnest end-to-end form (GitHub Action first, plugin if a user
needs it) to 15–20 real KiCad users recruited from KiCad Preflight's
existing users, KiCad forums, and r/KiCad — with one ask:

> Run it on the board you are about to order.

Recruitment posts are public-facing → drafted locally, posted only on
Rakshit's go-ahead. No advertising, no paid promotion (H-1B gate).

## Kill criteria (2–3 weeks from first user run)

- Fewer than 5 of 15–20 let it touch a real, about-to-be-ordered board, OR
- Fewer than 3 say they would have paid $29+ for the package it produced.

Kill means: stop FabReady as the lead build, write the anatomy (which
step users refused — branch fixes? BOM swaps? the package?), and move
to build #2 (SkillSentry) with that lesson recorded. Per the standing
failure rule, no direction closes on "it failed" without the anatomy
and at least one new experiment.

## Prove criteria

- Users let it modify real boards (the branch/PR diff is the trust test), AND
- At least one board goes to a fab on the agent's package and passes EQ
  first time, AND
- Users pull for more: "can it do PCBWay / assembly too?" — pull, not
  praise, is the signal.

## What we record per user (with their permission)

Board (repo or anonymised), fab, fixes applied/abstained, package
accepted?, EQ outcome, would-pay answer + amount, time saved estimate,
any fix they reverted and why (reverts are the highest-value data).

## Cost

Near zero: deterministic fixes + public catalogue lookups; any LLM use
is explanation-only on free tiers / local models. No paid API keys.
