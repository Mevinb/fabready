"""FabReady — fix, package, and prove a KiCad project is fab-ready.

Design invariants (see SPEC.md / docs/TOP5_FIXES.md):
- Pure stdlib core; no network in the default path.
- A fix is applied only when it can be verified afterwards.
- Abstain beats guess: unverifiable cases are flagged, never edited.
- The agent never pays and never places an order.
"""

__version__ = "0.0.1"
