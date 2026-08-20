# Phase 4 — eBay client

**Effort:** ~1 weekend
**AWS services:** S3, SSM Parameter Store, IAM

## Goal

See 20 real eBay listings in your terminal (or S3), sourced from the real Browse API.

## Tasks

- [ ] Register eBay dev account, get client ID/secret
- [ ] Store `EBAY_CLIENT_ID`/`EBAY_CLIENT_SECRET` in SSM Parameter Store (`SecureString`), never in code/env files committed to git
- [ ] OAuth client-credentials token fetch + in-memory cache (~2hr life), refresh on 401
- [ ] `search_active(query: str) -> list[RawListing]` against `GET /buy/browse/v1/item_summary/search`
  - `X-EBAY-C-MARKETPLACE-ID: EBAY_US` header
  - explicit `buyingOptions:{FIXED_PRICE}` filter (spec §5.3 — auctions with BIN silently disappear once bid)
  - `fieldgroups=EXTENDED` for `shortDescription`
- [ ] **Record/replay layer**: a flag that writes every raw API response to `fixtures/ebay/{hash}.json`, and a flag that reads from there instead of the network (spec §13 — build this now, not later)
- [ ] One hardcoded search, results dumped to a file (local or S3 `raw/{date}/{query}.json`)
- [ ] Rate budget tracking: log call count per day; hard-stop at 90% of your keyset's daily limit

## Acceptance criteria

- 20 real listings for a real query land in a JSON file you can read
- Re-running against the replay fixture produces identical output with zero live API calls

## Exam notes

- OAuth client-credentials grant vs. authorization-code grant — no user login needed here, direct parallel to IAM role-based auth (no long-lived keys)
- This phase deliberately has minimal AWS surface — it's the "boring but necessary" API-client work before the interesting Lambda wiring in Phase 6
