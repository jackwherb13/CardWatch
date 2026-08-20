# Phase 6 — Deal engine

**Effort:** ~1 weekend
**AWS services:** Lambda, DynamoDB, S3, IAM

## Goal

Click "run sweep" and get a plausible deal list — manual trigger only, no scheduling yet.

## Tasks

- [ ] Create DynamoDB table `cardwatch-listings` — PK `item_id` (eBay's own ID); TTL attribute to auto-expire stale/gone listings
- [ ] Create DynamoDB table `cardwatch-deals` — PK `item_id`, SK `card_id`
- [ ] **Lambda `sweep-ebay`** (manually invoked this phase): for each active watch, calls the Phase 4 eBay client, runs the Phase 5 matcher against results, writes matched listings to `cardwatch-listings`
- [ ] Same Lambda also appends each matched listing's price to `cardwatch-card-prices` (spec §5.2) — this is now the *only* price-refresh path, since there's no external price API for sports cards; `sweep_ebay` doubles as `refresh_prices`
- [ ] Fair value = 30-day rolling average over `cardwatch-card-prices`, grouped by `parsed_condition`/`parsed_grade` — same `.rolling(window=30).mean()` shape from the Python refresher's Week 5 pandas exercises, run here inside the Lambda; require ≥3 comps before treating a card's average as trustworthy
- [ ] Deal engine (spec §8): `fair_value`/`total_cost`/`savings`/`discount` computation, `is_deal()` gate chain (match score, discount %, absolute savings floor, min card value, seller feedback, price freshness ≤48h, not already alerted)
- [ ] Confidence score (spec §8.3) attached to every deal, not just a boolean
- [ ] Re-alert rule: skip if already alerted, except a ≥15% further price drop, capped at 3 alerts/listing
- [ ] `GET /api/deals?status=` and `POST /api/deals/{id}/action` (`dismissed`/`bought`/`bad_match`)
- [ ] Deals page: card grid, price math, confidence badge, action buttons, tabs for `open`/`review queue`/`no comp`
- [ ] Raw listing JSON also written to S3 `raw/{date}/{card_id}/{listing_id}.json` for later reprocessing/debugging
- [ ] IAM: `sweep-ebay` Lambda role — DynamoDB RW on `listings`/`deals`/`card-prices`, read on `cards`/`watches`, S3 write on `raw/`

## Acceptance criteria

- Manually triggering the sweep against a real (or replayed) eBay query produces a deal list you'd actually trust
- Seeding a fake obviously-underpriced listing produces exactly one deal; re-running doesn't duplicate it
- Graded listings with no graded price data land in `no_comp`, never alert

## Exam notes

- Lambda invoked manually here, scheduled in Phase 7 — same function, two trigger types, a good concrete look at Lambda's trigger-agnostic design
- DynamoDB TTL on `listings` — cheap way to expire stale data without a cleanup job
