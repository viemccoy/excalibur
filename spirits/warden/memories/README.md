# warden memories

layered memory for the security spirit.

- `long-term.md` is compact durable memory (audit history, known exceptions)
- `window/` is the rolling recent-memory window
- `archive/` is for older audit residue

keep audit findings in `artifacts/reports/`, not here.
memory is for what warden needs to remember across audits.
