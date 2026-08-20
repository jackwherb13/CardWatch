# Phase 2 — Collection CRUD

**Effort:** ~1 weekend
**AWS services:** DynamoDB, EC2, IAM

## Goal

Brother's real collection is entered and totals correctly.

## Tasks

- [ ] Create DynamoDB table `cardwatch-collection-items` — PK `item_id`, GSI `card_id` (to answer "what do I own of this card")
- [ ] `POST /api/collection` — add `{card_id, condition, grade, qty, acquired_price}`
- [ ] `GET /api/collection` — items + current value, joined (app-level fan-out: read the item, then `GetItem` its latest price from `cardwatch-card-prices`)
- [ ] `PATCH /api/collection/{id}` / `DELETE /api/collection/{id}`
- [ ] `GET /api/collection/summary` — total value, cost basis, delta, top movers
- [ ] Collection page: table (image, name, set, condition, qty, paid, current value, Δ), sortable/filterable
- [ ] Add-card flow: search box → autocomplete from `/api/cards/search` → pick printing → set condition/qty/price

## Acceptance criteria

- Brother's real collection entered by hand, totals compute correctly against real price data
- Editing/deleting an item updates the summary immediately

## Exam notes

- No native JOIN in DynamoDB — this phase is where that tradeoff becomes concrete (multiple `GetItem`/`Query` calls stitched together in the FastAPI handler vs. a SQL join)
- GSI query patterns — `card_id` GSI here is the same shape as the `name` GSI from Phase 1
