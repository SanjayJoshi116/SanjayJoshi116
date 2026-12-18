## Why

GitHub drops most `schedule` triggers and starts the rest late. In December 2026 the hourly poll fired 0–3 times a day, and the daily forced render (02:17 UTC) was dropped on 11 and 12 December. Profile updates now wait for a manual dispatch. A dropped trigger costs nothing, so more poll slots mean more of them land.

## What Changes

- Poll every 10 minutes instead of hourly, from 06:22 to 23:12 IST (UTC minutes `:02`–`:52`, kept off the forced render's `:17` minute and off the top of the hour).
- The daily forced render (02:17 UTC, 07:47 IST) and the push/manual triggers stay as they are.
- The change gate also compares the blob hashes of `data/profile.yml` and `scripts/render_profile.py` on the checked-out branch, so a later poll catches a push or manual render that was dropped or cancelled. With six times more polls, a queued poll is more likely to replace a pending push run in the shared concurrency group, and today's fingerprint can't see that change.
- Poll logs still print only `changed`/`unchanged`.

## Capabilities

### New Capabilities

### Modified Capabilities
- `profile-asset-generator`: poll cadence and window change (10-minute polls, 06:22–23:12 IST), and the poll also renders when the profile data or renderer differs from the last successful render.
- `profile-landing-page`: "hourly poll" wording in the deploy requirement becomes "poll"; no behaviour change there.

## Impact

- `.github/workflows/render-profile.yml`: cron entries and the gate step.
- `CLAUDE.md`: workflow description.
- `openspec/specs/profile-asset-generator/spec.md` (on archive).
- Actions minutes: free on a public repo. A skipped poll takes ~20 s.
- No renderer, test or fixture changes.
