# User ramp plan — FabReady

Written 2026-12-18, from what Rakshit's other repos actually taught us.
Gate status: H-1B gate ON — no advertising, no launch posts, no paid
listings. Asking for help is not advertising (standing ruling). Every
public-facing post below is drafted first and goes out only on
Rakshit's go-ahead, with the count stated.

## What the other repos taught us (measured, not guessed)

Portfolio baseline, checked 2026-12-18: 24 public repos, **2 stars and
31 forks in total**; SkillScan 0 stars / 7 forks / 22 issues+PRs,
KiCad Preflight 0 stars / 4 forks / 11 issues+PRs, FabReady 0 / 0 / 0.

1. **Starter issues are the only channel that ever brought people.**
   Every outside PR in the portfolio (9+) traced to a labelled starter
   issue (`good first issue` / `help wanted`) picked up by aggregators
   (goodfirstissue.org, helpwanted.dev, CodeTriage). SkillScan's first
   three outside PRs arrived the day after its starter issues were
   planted. Lesson: stock 2 grab-and-go issues per repo, always,
   replaced when claimed — spec inside the issue, exact files, worked
   example, checkable done-when, exact test command.
2. **Discovery shelves compound machines, not humans.** PyPI, registries,
   awesome lists, VS Code/Chocolatey listings all landed in Dec 2026;
   machine fetches and crawlers climbed, human adoption stayed flat
   (Dec 14 rescore: "discovery compounds, adoption flat"). Shelves are
   worth doing once, cheaply — they are not a user ramp.
3. **Search found nothing for months.** Web search had zero presence
   for the tools until late; GitHub topics and the words users actually
   search (`jlcpcb`, `kicad`, `dfm`, `bom`, `cpl`) are the findability
   layer. Set topics on day one, not month three.
4. **One-shot tools give users no reason to return.** Most portfolio
   tools are run-once CLIs. FabReady is different, and the ramp leans
   on it: ordering a board is a *recurring* moment, and every order is
   a new reason to run it. The ramp target is therefore not "downloads"
   but "boards ordered through it, repeatedly".
5. **People first** (Rakshit, 2026-11-16): users > contributors >
   audience. A tester with a real board beats 100 stars.
6. **Fast, kind handling converts.** Outside contributors who got a
   quick, simple, friendly reply came back; slow PR reviews stalled
   (one portfolio PR waited a month). The daily check flags waiting
   reviews so none sit.

## The funnel (what we count, weekly, via the daily check)

visitors/clones → local runs / Action uses → **test boards submitted**
→ boards ordered on FabReady's package → first-pass EQ passes →
would-pay answers → (post-India) paying users.
Stars/forks are reported but never treated as the score — the
portfolio's fork count is mostly habitual mass-forkers (checked
before ever being celebrated).

## Phases

### Phase A — Findable shelf (now, gate-safe, no posts)
- GitHub topics + description set (done 2026-12-18).
- 2 starter/help issues stocked at all times (standing rule).
- README leads with a worked example (real BOM in → report out).
- CI workflow so the repo shows green and contributors can test
  (done 2026-12-18: `.github/workflows/tests.yml`, suite runs on every
  push and PR).
- Cross-link from KiCad Preflight's README (our own repo, one line:
  "want it fixed, not just flagged? see FabReady") — 1 edit, own repo.

### Phase B — Prove-or-kill testers — PARTIALLY REOPENED (Rakshit, 2026-12-18)
"No public facing for now" — then clarified the same day: **Reddit is
out; the KiCad forum is OK.** One forum post, help-ask framing, drafted
first and posted only after Rakshit approves the exact text (1 post,
1 approval). Everything else public-facing stays off. For the record:
no KiCad *forum* post has been made before — the earlier KiCad-ecosystem
push was the Preflight PCM submission (Dec 17) and an upstream
InteractiveHtmlBom PR, not forum posts. Original plan:
The ramp's centre of gravity. Drafted first, posted only on his word:
- KiCad forum post, help-ask framing: "built a tool that fixes the
  top DFM holds and packages a board for JLCPCB — looking for 15–20
  people about to order a board to try it and tell me what breaks."
- ~~r/KiCad post~~ — dropped 2026-12-18 (Rakshit: Reddit out).
- Target: 15–20 testers in 2–3 weeks; success/kill per
  docs/PROVE_OR_KILL.md (<5 real boards = kill; ≥1 first-pass EQ +
  pull for more fabs = prove).
- Every tester gets a reply within a day; every bug they hit becomes
  either a fix or a stocked issue within the week.

### Phase C — Community embedding (ongoing, gate-safe)
- Genuine upstream participation in the KiCad ecosystem (the Nov 2026
  InteractiveHtmlBom contribution is the model): fix real problems in
  neighbouring tools, with FabReady mentioned only where relevant.
- PCM listing when the plugin exists (shelf precedent: Preflight's
  PCM merge request, Dec 2026).
- PyPI package + an awesome-kicad list entry once the CLI is stable
  (shelves Rakshit reopened Dec 15) — one-time, machine-facing.
- Publish the benchmark results (docs/BENCHMARK.md) as a repo page —
  KiCad users trust measured comparisons; needs his go-ahead (it is a
  public claim, not a post).

### Phase D — Launch (locked until after the India move)
Show HN, Hackaday, Product Hunt, r/KiCad launch post, EEVblog — the
whole Jan-2027-style launch stack that the gate paused for Preflight.
Drafts can be prepared; nothing goes out. This phase starts the same
week monetization switches on, so attention lands on a thing that can
charge.

## Targets

| When | Target |
|---|---|
| End of Dec 2026 | Shelf complete (Phase A) |
| Jan 2027 | Tester recruitment + prove-or-kill verdict — only if Phase B is reopened by Rakshit; otherwise engine hardening continues |
| Feb 2027 | ≥3 repeat users (second board through FabReady); PCM submitted if plugin ready |
| Switch-on (post-move) | First 10 paying packages within a month of Phase D |
