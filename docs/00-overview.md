# CardWatch — Build Overview

A sports-card collection tracker + eBay underpricing alerter, built on AWS as hands-on prep for the Cloud Practitioner exam (CLF-C02). One developer, one additional user (brother).

See `SPEC.md` (or the v0.1 doc) for full behavioral detail — matching rules, deal-engine gates, scan pipeline. This `docs/` folder breaks that spec into buildable phases.

## Stack

- FastAPI (Python 3.11+) on EC2 `t3.micro` — dashboard + scan upload endpoint
- DynamoDB — replaces the SQLite tables 1:1 by entity (see `01-phase-0...` for table list)
- Lambda + EventBridge cron — replaces in-process APScheduler jobs
- S3 — scan photos, raw eBay listing dumps
- SNS — deal notification dispatch (→ Lambda → Discord webhook)
- Cognito — hosted-UI login in front of the dashboard
- IAM — one role per Lambda + the EC2 instance role
- CloudWatch — logs + alarms; SSM Parameter Store — secrets
- Anthropic API — vision extraction for card scanning (not AWS)

## AWS service → exam topic map

| Service | What it's doing here | Exam topic it makes concrete |
|---|---|---|
| EC2 | Dashboard host | Instance lifecycle, instance roles vs. keys, security groups |
| DynamoDB | All app data | Data modeling without joins, on-demand capacity, GSIs, TTL |
| S3 | Scan photos, listing dumps | Event notifications, lifecycle rules, storage classes |
| Lambda | 5 functions (see phases) | Event-driven triggers (S3, EventBridge), execution roles |
| EventBridge | Cron for 2 scheduled jobs (`refresh_catalog`, `sweep_ebay`) | Scheduled rules vs. event bus patterns |
| SNS | Deal alert fan-out | Pub/sub, topic subscriptions |
| Cognito | Login for 2 users | User pools vs. identity pools, hosted UI, JWT validation |
| IAM | Per-component roles | Least privilege, role vs. user, policy documents |
| CloudWatch | Logs, alarms, budget alarm | Logs/metrics/alarms, billing alarms |
| SSM Parameter Store | Secrets (API keys, webhook URL) | Config management, `SecureString` |

## Phases

Each phase file has: goal, AWS services touched, task breakdown, acceptance criteria, exam notes. Build in order — each phase ends with something runnable.

1. `01-phase-0-account-hygiene.md` — AWS account setup, IAM, billing alarm
1b. `01b-phase-0.5-scaffolding.md` — FastAPI skeleton, repo layout, plain-CSS static shell
2. `02-phase-1-catalog.md` — catalog-metadata `PriceSource` adapter + DynamoDB `cards` table + search (no price API — see SPEC §5.2)
3. `03-phase-2-collection.md` — Collection CRUD + Collection page
4. `04-phase-2.5-scanning.md` — Photo scan pipeline (S3 + Lambda + Vision API)
5. `05-phase-3-price-refresh.md` — Scheduled catalog refresh Lambda + job-run tracking (fair value itself is now self-sourced in Phase 6)
6. `06-phase-4-ebay-client.md` — eBay OAuth client, one search, dumped to S3
7. `07-phase-5-matcher.md` — Matcher/scorer, offline pytest against fixtures
8. `08-phase-6-deal-engine.md` — Deal engine Lambda + `deals` table + Deals page
9. `09-phase-7-scheduler-notify.md` — EventBridge scheduling + SNS notifier + quiet hours
10. `10-phase-8-tuning.md` — Review queue, Status page, threshold tuning, Cognito

## Division of labor

This project's stated goal is Python + AWS fluency, not frontend. So: **Claude writes frontend code directly** (HTML/CSS/JS/`styles.css`, all 5 dashboard pages) rather than teaching it. **Jackson writes all Python** (parser, matcher, deal engine, Lambdas, boto3 CLI) himself, with Claude teaching/reviewing/verifying — same teach-then-hand-over pattern as the Python Refresher Plan.

## Non-negotiables carried through every phase

- Nightly/scheduled jobs must be idempotent — re-running must not duplicate data.
- Every Lambda/EC2 role is least-privilege, scoped to only the tables/buckets it touches.
- Stay under $10/mo AWS spend; billing alarm at $5 (Phase 0).
- Don't tune the matcher against the live eBay API — use saved fixtures (Phase 5).
