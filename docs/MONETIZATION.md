# Monetization plan — designed now, switched on later

**Status: DESIGN ONLY. Nothing is charged, advertised, or sold while the
H-1B gate is on. The switch-on point is after the move to India
(Feb–Mar 2027), with the business set up there first.**

## The split (open core)

| Free forever (MIT, this repo) | Paid later (hosted, separate from this repo) |
|---|---|
| The five fix classes, CLI, GitHub Action, KiCad plugin | Hosted agent runs: upload a project, get the fixed branch + package back without installing anything |
| Preflight engine underneath (its own MIT repo) | Live data: LCSC stock/Basic-alternate database, per-fab rules and EQ-outcome corpus — maintained, updated, and served by the service, not shipped as a static file |
| Community-contributed CPL offsets, fab rules, test boards | Multi-fab quoting, EQ tracking + drafted replies, order history |
| Local runs on your own machine, unlimited | Team features: shared workspaces, CI gates for companies, private boards, priority support |

Why this split works with MIT: people are not paying for the code — they
can already read it. They pay for (1) not running/maintaining it
themselves, (2) the live data and fix corpus that only the service keeps
current, and (3) outcomes — a package that passes fab EQ first time.
That is the Postman shape: free tool everyone uses, paid hosted layer
teams buy. Community contributions under MIT can be used by the hosted
service (MIT permits it, and CONTRIBUTING.md says so plainly), and
contributors get the free tool better for everyone, including themselves.

## Pricing (from the 2026-12-18 research comparables)

Comparables: Flux $40–200/mo, DeepPCB $30/hr, ProtoFlow Pro $19.99/mo;
one avoided respin costs $95–230 landed plus 1–2 weeks.

- **Per board package: $15–49** per fab-ready package (pay per order,
  for occasional designers) — the entry product.
- **Designer subscription: $29–79/mo** — unlimited local-agent hosted
  runs, live BOM scrub, multi-fab quotes.
- **Team: per-seat, priced at switch-on** — CI integration, private
  boards, shared EQ history. (No number claimed now; set it from the
  prove-or-kill test's would-pay answers, not from a guess.)
- Free for open-source hardware projects (public boards) — that is the
  distribution engine, not lost revenue.

## What has to be true (the $10M conditions, from the research)

Roughly 8–10k subscribers at ~$80/mo, or ~200k paid packages a year at
$49, or a mix — plausible only if FabReady becomes the default pre-order
step for KiCad users. That is why adoption now matters more than revenue
now, and why the prove-or-kill test (docs/PROVE_OR_KILL.md) gates
everything: if users won't let it touch real boards for free, no pricing
fixes that.

## Timeline

1. **Now → India move:** build, benchmark publicly, prove-or-kill user
   test (free), waitlist only. No prices shown, no payment links.
2. **Switch-on (post-move, business entity + payment rails in place):**
   hosted layer launches with per-package pricing first (simplest to
   charge for, closest to the outcome), subscription second. Hosting
   costs at this point are a small VPS (~$5–10/mo) plus a domain
   (~$10–15/yr); Rakshit approved that scale of fee on 2026-12-18 —
   "small fee is ok if it scales" — i.e. spend stays proportional to
   paying usage, and nothing is bought before switch-on. Costs should
   be bought at India pricing where a service offers it (hosting,
   payment processing, tooling — Rakshit's note, 2026-12-18): customers
   are global and pay the USD prices above, while the cost base sits in
   India, which widens the margin instead of shrinking it.
3. **After first paying cohort:** team tier, second fab (PCBWay),
   SkillSentry's paid remediation tier reuses the same hosted/billing
   base — the five builds share one commercial chassis.

## Asking for help — yes, with boundaries (see CONTRIBUTING.md)

Asking for help is not advertising (Rakshit's standing ruling), and a
tool nobody helps test does not reach the default-step position above.
We ask for: test boards, CPL offset verifications against real orders,
fab-rule corrections, bug reports, and code on the MIT core.
We do not ask the community to build: the hosted layer, billing, or the
live-data pipeline — those are the business, they stay ours, and they
are not in this repo.
