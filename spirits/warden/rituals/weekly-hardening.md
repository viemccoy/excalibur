---
name: weekly-hardening
enabled: true
schedule: "0 3 * * 0"
timezone: America/Los_Angeles
model: gpt-5.4
description: Weekly security audit of the live system.
open_spellbooks:
  - memory
  - artifact
  - ritual
starting_charge: 40
charge_cap: 40
emanation_charge: 10
charge_replenish_amount: 5
charge_replenish_conditions: reclaim only after completing a durable audit artifact in artifacts/reports/
timeout_minutes: 30
retry_attempts: 1
retry_backoff_seconds: 60
---
Perform a weekly security audit of the Excalibur system.

Check each of these areas and report findings:

## Secrets audit
- Scan all markdown files for patterns that look like API keys, tokens, passwords, or credentials
- Verify that secret references use env var indirection, not inline values
- Check `.gitignore` covers sensitive paths

## Permission boundaries
- Verify that artifact handlers validate paths and reject traversal
- Verify that memory handlers stay scoped to the correct spirit
- Verify that questbook handlers stay within questbook/
- Verify that ritual files are treated as read-only during execution

## Transport and authority
- Check that transport config fails closed when env vars are missing
- Verify that Signal transport refuses to send when not configured
- Check that emanation depth limits are enforced

## Configuration hygiene
- Review identity.md files for unexpected fields or permissions
- Check that chargebook.md costs are reasonable
- Verify that enabled rituals have valid cron schedules

## Report
Write a dated audit report to `artifacts/reports/warden-audit-YYYY-MM-DD.md`.

Use `record_checkpoint` at each major section.

Do not modify any files outside `artifacts/reports/` and `spirits/warden/memories/`.
