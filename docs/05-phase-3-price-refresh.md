# Phase 3 — Scheduled catalog refresh

**Effort:** a day or two (smaller than originally scoped — see note below)
**AWS services:** EventBridge, Lambda, DynamoDB, IAM, CloudWatch

## Goal

Catalog stays current on its own, no manual trigger. Job-run tracking infrastructure is in place for later phases.

## Note: this phase shrank

Originally this phase also refreshed prices from an external API daily. Since sports cards have no free grade-specific price API (`SPEC.md` §5.2), fair value is now self-sourced from `sweep_ebay`'s own matched listings — there's no separate price-refresh job. That logic moved into Phase 6/7 (`sweep_ebay` IS the price-refresh job now). This phase is left with just the catalog-metadata refresh and the shared job-run tracking table.

## Tasks

- [ ] **Lambda `refresh-catalog`** — calls `PriceSource.search_cards`/`get_card` (or re-reads the seed CSV) for new/changed cards, upserts `cardwatch-cards`
- [ ] EventBridge rule: `refresh-catalog` weekly
- [ ] DynamoDB table `cardwatch-job-runs` — PK `job`, SK `started_at`; every scheduled Lambda (this one and, later, `sweep_ebay`) writes a run record (start/finish, items processed, status/error) here
- [ ] IAM: `refresh-catalog` Lambda role — writes only `cardwatch-cards`
- [ ] CloudWatch alarm: `refresh-catalog` failure (nonzero exit / logged error)

## Acceptance criteria

- Two consecutive unattended weekly runs update the catalog with zero manual steps
- `cardwatch-job-runs` has a row for each run, readable for the Status page (Phase 8)
- No price/value chart expected yet — that lands once Phase 6/7's self-sourced rolling average has real history

## Exam notes

- EventBridge scheduled rules vs. cron-on-a-box — this is the direct replacement for APScheduler, and the exam's "event-driven / serverless scheduling" topic
- Lambda timeout/retry behavior on a scheduled invoke
