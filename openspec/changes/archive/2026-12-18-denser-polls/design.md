## Context

See proposal.md (Why). The `render` job restores the last saved fingerprint from `actions/cache`, computes `.push-fp/now` with `render_profile.py --fingerprint` (or writes `error`), and the `gate` step skips the render only for a non-daily `schedule` run whose fingerprint matches. Every live run shares the concurrency group `render-profile` with `cancel-in-progress: false`. GitHub keeps at most one pending run per group, and a newly queued run cancels the pending one.

## Goals / Non-Goals

**Goals:** more landed polls a day; no lost render when a pending push or dispatch run is replaced by a poll.

**Non-Goals:** reliable timing (not possible with GitHub cron); triggers from other repos (`repository_dispatch`, rejected for now: needs write tokens in the private card repos); external cron services; renderer changes.

## Decisions

- **Cron slots.** Three entries cover 00:52–17:42 UTC (06:22–23:12 IST) every 10 minutes: `52 0 * * *`, `2-52/10 1-16 * * *`, `2-42/10 17 * * *`. Minutes end in 2: off the top of the hour, where GitHub load peaks, and never equal to the daily `17 2` slot, so the forced run and a poll never fire in the same minute and replace each other in the queue. Alternative: every 5 minutes. Rejected: twice the runs for little gain, and more pending-run churn.
- **Gate input hash.** After the fingerprint step, if `.push-fp/now` is not `error`, append `git hash-object data/profile.yml scripts/render_profile.py` (the checked-out branch tip) to it. The `error` check still works because the file is only appended to when it isn't `error`. This is done in the workflow, not in `--fingerprint`: it's about the profile repo's own checkout, which the renderer deliberately leaves out of the push-time digest (bot commits would change it every run). Only these two files are hashed, matching the push trigger's `paths`, so asset commits don't re-trigger. Alternative: a separate concurrency group for polls. Rejected: polls would then render in parallel with push runs and race on the commit.
- **Daily forced render kept** at `17 2 * * *`. It is the only run that renders even when nothing changed (stars and stats), and it's one more chance a day.

## Risks / Trade-offs

- [The first poll after deploy sees a new fingerprint format and renders once] → harmless; it's one extra render.
- [Many polls land in a burst and queue] → each skipped poll takes ~20 s and the queue holds one pending run, so bursts collapse.
- [GitHub may still drop most slots] → expected; the gain is in the number of attempts. Check the run list a few days after merge and note the observed rate in CLAUDE.md.

## Migration Plan

Merge to `main`; the new cron applies on GitHub's next schedule reload. Rollback: revert the workflow commit.
