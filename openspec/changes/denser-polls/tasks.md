## 1. Workflow

- [x] 1.1 Replace the hourly poll cron with the three 10-minute entries (`52 0 * * *`, `2-52/10 1-16 * * *`, `2-42/10 17 * * *`), keeping `17 2 * * *`
- [x] 1.2 Append the blob hashes of `data/profile.yml` and `scripts/render_profile.py` to `.push-fp/now` when it isn't `error`, printing nothing
- [x] 1.3 Update the workflow comments to match

## 2. Docs

- [x] 2.1 Update the workflow line in `CLAUDE.md` (cadence, window, gate inputs, dropped-trigger note)

## 3. Verify

- [x] 3.1 Lint the workflow YAML and check the cron expressions cover 06:22–23:12 IST with no `:17` slot
- [ ] 3.2 Open a PR; the `check` job is green
- [ ] 3.3 After merge, a manual dispatch renders and deploys, and the next landed poll logs `unchanged`
- [ ] 3.4 A few days after merge, count scheduled runs per day and record the observed rate in `CLAUDE.md`
