"""One module per fix class. Each module must expose:

    check(project)   -> findings it can answer
    plan(project)    -> list of planned edits, or Abstain(reason)
    apply(project, plan) -> edited copy (never in place)
    verify(before, after) -> bool; False means revert + report

Classes (docs/TOP5_FIXES.md):
    FIX-1 silk_clip     FIX-2 outline_snap    FIX-3 zone_refill
    FIX-4 cpl_fix       FIX-5 bom_scrub
"""
