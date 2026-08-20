# Phase 1 — Catalog (PriceSource adapter + DynamoDB)

**Effort:** ~1 weekend
**AWS services:** DynamoDB, IAM

## Goal

Search a real card catalog in a browser and get printings back, backed by DynamoDB instead of SQLite.

## Decided

- **Game: sports cards.** No free grade-specific price API exists (see `SPEC.md` §5.2), so `PriceSource` is catalog-metadata only (name/set/year/card number) — no `get_prices()`. Fair value comes from our own eBay sweeps in Phase 6/7, not an external API.
- **Catalog source: still open.** No API picked yet. Fallback: hand-seed a CSV of the watchlist's own cards (small — this is watchlist-scale, not "every card ever printed") and load it into `cardwatch-cards` directly, skipping a live catalog API for v1.

## Tasks

- [ ] Write the `PriceSource` Protocol (pure Python, no AWS): `search_cards`, `get_card` — no `get_prices`
- [ ] Implement it against a catalog source (API if one turns up; otherwise a CSV loader)
- [ ] Create DynamoDB table `cardwatch-cards` — PK `card_id` (`{game}#{external_id}`), GSI on `name` for fuzzy search fallback
- [ ] Create DynamoDB table `cardwatch-card-prices` — PK `card_id`, SK `{fetched_at}#{condition}`, append-only (populated later by `sweep_ebay` in Phase 6, not by this phase)
- [ ] IAM: EC2 instance role gets read/write on both tables (this is the role the FastAPI app runs under)
- [ ] `GET /api/cards/search?q=&game=` — proxies to `PriceSource.search_cards`
- [ ] `GET /api/cards/{id}` — card + price history from `cardwatch-card-prices` (will be empty until Phase 6 starts populating it)

## Acceptance criteria

- Searching a real player/set in a browser returns real printings
- No price data expected yet in this phase — that's Phase 6/7's job now, not Phase 1's

## Exam notes

- DynamoDB PK/SK design — why `{fetched_at}#{condition}` as a sort key enables both "newest price" and "price history" queries with one access pattern
- GSI vs. table scan — the `name` GSI exists because DynamoDB can't do a `LIKE` query on the base table
- On-demand vs. provisioned capacity — on-demand is right here (unpredictable, low, bursty traffic)
