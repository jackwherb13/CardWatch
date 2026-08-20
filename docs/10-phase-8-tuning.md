# Phase 8 — Review queue, Status page, Cognito

**Effort:** ~1 weekend
**AWS services:** Cognito, CloudWatch, IAM

## Goal

False positive rate is tolerable, and the dashboard is no longer wide open on the internet.

## Tasks

- [ ] `GET /api/deals/review` — 0.50–0.75 match queue
- [ ] `POST /api/deals/review/{item_id}` → `{card_id | null}` — human correction feeds back into matcher tuning (log title + reason, periodically add negative tokens per spec §7.2)
- [ ] Status page: job runs, API calls used today vs. budget, price data freshness, error log
- [ ] Cognito user pool, hosted UI, self-signup **disabled**, 2 users (you + brother)
- [ ] Dashboard middleware: no valid JWT → redirect to hosted login; validate ID token via JWKS (check `aud`/`exp`) on return
- [ ] Security group: 443/80 open, SSH restricted to your IP
- [ ] CloudWatch dashboard (optional but useful) pulling together job-run status + API budget + error counts in one view
- [ ] IAM final pass: confirm every role from Phases 1–7 is still least-privilege (nothing accumulated `*` along the way)

## Acceptance criteria

- Incognito browser can't reach the dashboard without logging in
- A week of real alerts run with a tolerable false-positive rate (spec's own bar: "one bad alert a week is fine; five a day and he mutes it")
- Status page accurately reflects real job history and budget usage

## Exam notes

- Cognito user pools (authentication) vs. identity pools (AWS credential vending) — not needed here, know why
- JWT validation flow: signature via JWKS, `aud`/`exp` checks — the actual mechanics behind "Cognito protects this page"
- Security groups are stateful, instance-level (vs. NACLs) — last chance in this project to exercise that distinction
