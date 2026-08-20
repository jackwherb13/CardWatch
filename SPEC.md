# CardWatch — Spec v0.2 (AWS)

A personal card-collection tracker with an eBay underpricing alerter, built on AWS as hands-on Cloud Practitioner (CLF-C02) prep.

**Audience:** one developer (you), one user (your brother).

See `docs/00-overview.md` for the phase-by-phase build breakdown this spec maps to.

---

## 1. Goals

1. Track what cards your brother owns, in what condition, and what he paid.
2. Show what the collection is worth now, and how that's moved over time.
3. Watch eBay for active listings of cards he owns or wants that are priced meaningfully below market, and push him an alert.
4. Get real, hands-on practice with EC2, DynamoDB, S3, Lambda, Cognito, SNS, EventBridge, IAM, CloudWatch, and billing — every service gets a real job, nothing decorative.

## 2. Non-goals (v1)

- No buying, bidding, or checkout automation. Alerts link out to eBay; a human clicks.
- No multi-user accounts beyond the two of you. Cognito is for the login *experience*, not user management at scale.
- No native mobile app. Responsive web page, camera capture via the standard file input (§9.2), push via Discord.
- No marketplaces other than eBay.
- No portfolio/investment advice framing. It reports numbers, it doesn't recommend trades.

## 3. Stack

| Layer | Choice | Note |
|---|---|---|
| Backend | FastAPI (Python 3.11+) on EC2 `t3.micro` | single process, systemd unit |
| DB | DynamoDB, on-demand capacity | one table per entity, see §6 |
| Scheduler | EventBridge cron rules → Lambda | replaces in-process APScheduler |
| Frontend | Plain HTML/CSS/JS, no framework, no bundler | served as static files by FastAPI |
| HTTP client | `httpx` (async) | |
| Vision / NLP | Anthropic API | card scanning + query parsing, swappable (§9.11) |
| Image handling | Client-side `OffscreenCanvas` resize; Pillow server-side for thumbs | full-size photos never persist past confirm |
| Storage | S3 | scan photos, raw eBay listing dumps |
| Notifications | SNS → Lambda → Discord webhook | see §11 |
| Auth | Cognito hosted UI | two users, self-signup disabled |
| Secrets | SSM Parameter Store | never in code, env files, or DB |
| Deploy | EC2 + Lambda, IAM roles per component | |

## 4. Architecture

```
EventBridge (cron: weekly/45min) ──► Lambda refresh_catalog / sweep_ebay
                                               │                    │
                                       PriceSource API       eBay Browse API
                                       (catalog metadata          │
                                        only — no prices)          ▼
                                               │            Matcher/Scorer
                                               ▼                    │
                                         DynamoDB: cards            ▼
                                                            DynamoDB: listings, card_prices
                                                            (fair value = self-sourced rolling
                                                             average of our own matched listings)
                                                                     │
                                                                     ▼
                                                            Deal engine (in-Lambda)
                                                              │
                                                         DynamoDB: deals
                                                              │
                                                    SNS topic ──► Lambda ──► Discord webhook

EC2 "app" (FastAPI, systemd)
   ├─ dashboard pages (Collection/Deals/Watchlist/Status), Cognito-gated
   ├─ POST /api/scan/batch/*/image  ──► S3 scans/{batch}/{id}.jpg
   └─ reads/writes DynamoDB directly for CRUD (collection_items, watches)

S3 scans/ ObjectCreated ──► Lambda "scan-extractor" ──► VisionExtractor (Anthropic API)
                                   │
                                   ▼
                          DynamoDB: scans (resolution state, polled by EC2/UI)

Cross-cutting: IAM roles per Lambda/EC2 · CloudWatch logs+alarms · billing alarm · SSM secrets
```

---

## 5. External data sources

### 5.1 The core constraint

eBay will give you **active listings** freely, but **not sold prices**. The Finding API is retired; Marketplace Insights (90-day sold history) is a Limited Release generally refused to individual developers. Do not design around getting it.

Consequence: **fair value comes from a card price API, not from eBay comps.** eBay is only the source of *candidate deals*.

### 5.2 Price source — catalog only, no paid price API (sports cards)

**Decided: sports cards.** There's no free, structured, grade-specific sports-card price API — the closest thing (SportsCardsPro / PriceCharting, same company) gates programmatic API/CSV access behind a paid "Legendary" subscription; 130point.com has the data but no API, only a scrapable web page. Rather than pay for or scrape a third-party price source, **v1 sources fair value entirely from our own eBay data**, which also keeps the pricing logic AWS-native (Lambda + DynamoDB math) instead of an external dependency.

`PriceSource` is kept as a **catalog-metadata-only** adapter — card identity (name, set, year, card number), never a price:

```python
class PriceSource(Protocol):
    async def search_cards(self, q: str) -> list[CatalogCard]: ...
    async def get_card(self, external_id: str) -> CatalogCard: ...
    # no get_prices() — sports cards have no free source for it (see below)
```

No catalog source has been picked yet — candidates to evaluate in Phase 1 are hand-built seed data (a CSV of the watchlist's own sets/cards, since watchlist size is small) or a scraped/licensed checklist source if one turns up. This is lower-stakes than the price question: worst case, catalog rows are entered by hand for the cards actually being watched.

**Fair value = self-sourced 30-day rolling average**, computed from listings *our own* `sweep_ebay` job has matched over time (spec §6, `cardwatch-card-prices`), grouped by `parsed_condition`/`parsed_grade`. This reuses exactly the `pandas` `.rolling(window=30).mean()` mechanics from the Python refresher, just running inside a Lambda instead of a notebook. There's no separate `refresh_prices` job hitting an external API — `sweep_ebay` (§5.3, §8) *is* the price-refresh job now, since every matched listing both feeds the deal engine and extends the price history.

**Tradeoff to carry forward:** these are active-listing prices, not confirmed sold prices (eBay doesn't give sold data away either, per §5.1) — so "fair value" is inherently softer/noisier than a paid grade-bucketed sold-price API. The §7.3 condition/grade parsing and multipliers matter more here to compensate, and a card needs a real history (≥3 comps, per the deal-engine's own rule) before its fair value is trustworthy — a brand-new watch has no fair value at all for its first few sweeps. **v2 upgrade path:** swap in SportsCardsPro's paid API behind the same `card_prices` table shape if the self-sourced average proves too noisy.

### 5.3 eBay Browse API

- Endpoint: `GET https://api.ebay.com/buy/browse/v1/item_summary/search`
- Auth: application access token via OAuth client-credentials grant. No user login, no seller account. Cache the token (~2h life), refresh on 401.
- Scope: `https://api.ebay.com/oauth/api_scope`
- Required header: `X-EBAY-C-MARKETPLACE-ID: EBAY_US`

Behaviors to encode in the client:

- **Only fixed-price listings return by default.** An auction with Buy It Now shows both options until it gets a qualifying bid, then drops to `AUCTION` and disappears from default results. Use `buyingOptions` explicitly.
- Max 10,000 items per search (pagination cap, irrelevant at this scale).
- `sort=EndingSoonest` supported (useful later for auction sniping).
- Useful filters: `filter=buyingOptions:{FIXED_PRICE},price:[..250],priceCurrency:USD,itemLocationCountry:US,conditions:{USED|NEW}`
- `fieldgroups=EXTENDED` returns `shortDescription`, which helps matching.

**Rate budget.** Standard keysets get ~5,000 Browse calls/day (confirm actual limit in the developer console). One search call per watched card per sweep:

| Watched cards | Sweeps/day at 5,000 calls | Interval |
|---|---|---|
| 50 | 100 | ~15 min |
| 150 | 33 | ~45 min |
| 400 | 12 | ~2 hr |
| 1,000 | 5 | ~5 hr |

- Track call count per day in `cardwatch-job-runs`; hard-stop at 90% of budget.
- `watches.priority` column — high-value cards swept every cycle, long tail every 4th.
- Don't watch the whole collection by default. Watch cards above a value floor plus explicit wishlist.

### 5.4 Terms

Use the official API, don't scrape. eBay's API License Agreement restricts data retention/redistribution — fine for a private two-person tool that never republishes listing data, but don't put it on the open internet with public signup.

---

## 6. Data model (DynamoDB)

One table per entity — access-pattern-first key design, not a direct port of a relational schema.

| Table | PK | SK / GSI | Notes |
|---|---|---|---|
| `cardwatch-cards` | `card_id` (`{game}#{external_id}`) | GSI on `name` | catalog: one item per printing |
| `cardwatch-card-prices` | `card_id` | SK `{fetched_at}#{condition}` | append-only; query SK range for history/value chart |
| `cardwatch-collection-items` | `item_id` | GSI `card_id` | what he actually owns |
| `cardwatch-watches` | `card_id#kind` | attribute `priority` | what to hunt for on eBay |
| `cardwatch-listings` | `item_id` (eBay's own ID) | TTL attribute | every listing seen; auto-expires stale ones |
| `cardwatch-deals` | `item_id` | SK `card_id` | deals surfaced |
| `cardwatch-scans` | `scan_id` | GSI `batch_id` | photo-scan pipeline state |
| `cardwatch-job-runs` | `job` | SK `started_at` | ops: run history, API call counts |

Fields per table (mirroring the original SQLite design's columns):

- **cards**: `game`, `external_id`, `name`, `set_code`, `set_name`, `collector_number`, `finish`, `rarity`, `image_url`, `search_terms`
- **card_prices**: `source`, `condition`, `price_usd`, `fetched_at`
- **collection_items**: `card_id`, `condition`, `grade`, `quantity`, `acquired_price`, `acquired_at`, `notes`, `created_at`
- **watches**: `card_id`, `kind` (`owned`|`wishlist`), `min_discount_pct`, `max_price`, `priority`, `active`, `last_swept_at`
- **listings**: `card_id`, `title`, `price`, `shipping`, `total_cost`, `currency`, `buying_option`, `condition_raw`, `parsed_condition`, `parsed_grade`, `seller_name`, `seller_feedback_pct`, `seller_feedback_cnt`, `item_location`, `url`, `image_url`, `match_score`, `match_reasons` (JSON), `first_seen_at`, `last_seen_at`, `status`
- **deals**: `card_id`, `fair_value`, `total_cost`, `discount_pct`, `savings_usd`, `confidence`, `created_at`, `notified_at`, `user_action`
- **scans**: `batch_id`, `image_path` (S3 key), `thumb_path`, `captured_at`, `status`, `vlm_raw`, `extracted_name`, `extracted_set_code`, `extracted_number`, `extracted_grade`, `extracted_cert`, `legibility`, `match_tier`, `confidence`, `candidate_card_ids`, `chosen_card_id`, `collection_item_id`, `error`
- **job_runs**: `started_at`, `finished_at`, `api_calls`, `items_seen`, `deals_found`, `status`, `error`

**Tradeoff vs. SQLite:** no free joins. `GET /api/collection` (items + current value) becomes an app-level fan-out — read the item, then `GetItem` its latest price — instead of one SQL statement. This is a deliberate exam-topic tradeoff, not an oversight.

### S3 layout

- `raw/{yyyy-mm-dd}/{card_id}/{listing_id}.json` — one object per matched listing, for reprocessing/debugging
- `scans/{batch_id}/{scan_id}.jpg` — full-size scan uploads; lifecycle rule deletes after confirm
- `thumbs/{scan_id}.jpg` — 400px kept permanently as proof of ownership (~40KB × 1000 cards ≈ 40MB)

---

## 7. Matching: listing → card

The hard part. eBay titles are keyword soup written by sellers optimizing for search, not for you.

### 7.1 Query construction

Precompute `cards.search_terms` per card, conservative to start: `{name} {set_name} {collector_number}`. Log raw result count per card; 0 results across three sweeps → flag "query needs tuning" in the UI.

### 7.2 Verification score

Never trust that eBay returned the right card. Score every result title:

| Signal | Weight |
|---|---|
| All name tokens present (case/punct-insensitive) | 0.40 |
| Collector number present | 0.25 |
| Set name or set code present | 0.20 |
| Finish matches (foil/holo/reverse) or absent from both | 0.15 |

Subtract for **negative tokens** — any hit is a hard reject, not a deduction: `lot, bundle, "x10", proxy, custom, fake, repro, reprint, altered, sticker, "art card", "code card", "digital", ptcgo, mtgo, arena, "you pick", "your choice", "read description", empty, box, pack, booster, "for parts", damaged` (unless explicitly watching for damaged).

Also hard-reject if `additionalImages` count is 0 *and* price is a suspicious outlier — no photos on an underpriced single is the classic scam pattern.

**Threshold: `match_score >= 0.75` to be deal-eligible.** 0.50–0.75 → `status='review'`, manual review queue. Under 0.50 → discard.

### 7.3 Condition and grade parsing

Regex the title — eBay's `condition` field is uselessly coarse (`NEW`/`USED`):

```
grade:      /\b(PSA|BGS|CGC|SGC)\s*(10|9\.5|9|8\.5|8|7|6|5)\b/i
condition:  /\b(NM|near\s*mint|LP|lightly\s*played|MP|moderately\s*played|
             HP|heavily\s*played|DMG|damaged|mint|excellent|good|poor)\b/i
```

- Graded listing, no graded fair value on hand → **skip, do not alert.** `status='no_comp'`, separate UI bucket.
- No condition stated → **assume LP, not NM.** Sellers advertise NM when they have it; silence means worse.
- Apply the condition multiplier only if the price source lacks per-condition data:

| Condition | Multiplier vs NM |
|---|---|
| NM | 1.00 |
| LP | 0.85 |
| MP | 0.70 |
| HP | 0.55 |
| DMG | 0.40 |

---

## 8. Deal engine

### 8.1 Core computation

```python
fair_value = market_price(card, parsed_condition, parsed_grade)
total_cost = listing.price + listing.shipping
savings    = fair_value - total_cost
discount   = savings / fair_value
```

### 8.2 Alert gates (ALL must pass)

```python
def is_deal(listing, card, cfg) -> bool:
    return (
        listing.match_score      >= 0.75
        and discount             >= (watch.min_discount_pct or cfg.min_discount)   # default 0.30
        and savings              >= cfg.min_savings_usd                            # default 5.00
        and fair_value           >= cfg.min_card_value                             # default 8.00
        and listing.total_cost   <= (watch.max_price or inf)
        and listing.seller_feedback_pct >= 95.0
        and listing.seller_feedback_cnt >= 10
        and listing.buying_option in ("FIXED_PRICE", "BEST_OFFER")
        and price_data_fresh(card, max_age_hours=48)
        and not already_alerted(listing.item_id, card.id)
    )
```

Two conditions people forget: **`savings >= min_savings_usd`** (percentage alone isn't a signal — a $4 card at 60% off shouldn't spam like a $400 card at 60% off), and **`price_data_fresh`** (stale fair value makes every listing look like a deal or none do — refuse to evaluate against data older than 48h, log it loudly).

### 8.3 Confidence score

```
confidence = 0.5 * match_score
           + 0.2 * condition_certainty     # 1.0 if stated, 0.5 if inferred
           + 0.15 * price_freshness        # decays over 48h
           + 0.15 * seller_quality         # feedback-based
```

Alert instantly above 0.8; batch into a daily digest between 0.6 and 0.8.

### 8.4 Re-alerting

Already-alerted listings don't re-alert, **except** a further ≥15% price drop from the previously alerted price. Cap at 3 alerts per listing ever.

### 8.5 Why the discount exists — teach the UI to ask

Before he clicks buy, the deal card should surface reasons a discount might not be a discount: wrong printing (collector-number check catches most), condition worse than stated, counterfeit (especially high-value vintage), international seller with slow shipping/customs, auction not yet finished, stale/thin fair value.

Show `fair_value`, its `fetched_at`, `match_reasons`, and parsed condition on every deal card. Make the reasoning inspectable — you'll spend the first month tuning thresholds and can't tune what you can't see.

---

## 9. Card scanning (photo → collection)

The primary way cards enter the collection. Typing 200 cards by hand is how this project dies at card fifty.

### 9.1 The governing rule

**The vision model transcribes text printed on the card. It never identifies the card from its own knowledge.**

Modern cards print their own primary key (collector number, set code, language) specifically so they're machine-readable. Reading that is transcription, which vision models do reliably. Asking "what card is this?" is recall, which they hallucinate confidently and undetectably. A wrong set code → wrong `card_id` → wrong fair value → quietly poisons both the collection total and the deal engine.

Same rule as the matcher: **the model extracts, the catalog resolves.**

### 9.2 Capture

No native app. Plain HTML, works in mobile Safari and Chrome:

```html
<input type="file" accept="image/*" capture="environment" multiple>
```

**Downscale client-side before upload** — a modern phone photo is 8–12MP/4MB; the model needs nothing close, and he'll be on cell data in a card shop.

```javascript
// Longest edge to 1400px, JPEG q=0.85 → ~250KB, still reads a 9pt collector number
async function shrink(file, maxEdge = 1400) {
  const bmp = await createImageBitmap(file);
  const scale = Math.min(1, maxEdge / Math.max(bmp.width, bmp.height));
  const c = new OffscreenCanvas(bmp.width * scale, bmp.height * scale);
  c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
  return c.convertToBlob({ type: 'image/jpeg', quality: 0.85 });
}
```

1400px is the floor for reliably reading collector numbers. Don't drop to 800px to save bandwidth — it breaks the thing that makes this work.

### 9.3 Extraction prompt

```python
SCAN_PROMPT = """You are transcribing text printed on a trading card photo.

Report ONLY what is legibly visible in the image. Do NOT use prior knowledge
of this card. If a field is blurred, cropped, or absent, return null.
Returning null is correct and expected — a guess is worse than a gap.

Return ONLY JSON, no prose, no code fences:
{
  "is_card": bool,
  "side": "front" | "back" | "unclear",
  "is_graded_slab": bool,
  "name": str|null,              // exact name as printed
  "set_code": str|null,          // e.g. "MH2", "LOB-EN"
  "set_name": str|null,          // if spelled out
  "collector_number": str|null,  // e.g. "138/303", "4/102", "LOB-EN001"
  "language": str|null,          // 2-letter code if printed
  "year": str|null,
  "artist": str|null,            // pre-2015 fallback key
  "cert_number": str|null,       // slab label only
  "grade": str|null,             // e.g. "PSA 9", slab label only
  "foil_visible": bool|null,     // true only on obvious rainbow sheen
  "legibility": "clear" | "partial" | "poor",
  "notes": str|null              // e.g. "glare over bottom margin"
}"""
```

`is_card`, `side`, `legibility` exist so the pipeline can tell "card back" and "photo of a dog" apart from "extraction failed," and prompt a retake instead of silently producing garbage.

### 9.4 Resolution to catalog

Try keys in strict order, stop at first hit. Confidence comes from *which tier matched*, not the model's self-report:

| Tier | Key | Confidence |
|---|---|---|
| 1 | `cert_number` → grader lookup | 0.98 |
| 2 | `set_code` + `collector_number` | 0.95 |
| 3 | `collector_number` + fuzzy name | 0.85 |
| 4 | `set_name` + name exact | 0.75 |
| 5 | name exact, multiple printings | 0.50 → user picks |
| 6 | name fuzzy only | 0.30 → user picks |
| — | nothing legible | fail → retake, or text-search fallback (§9.8) |

Tiers 1 and 2 are exact lookups against `cardwatch-cards`. Most scans never touch fuzzy matching at all.

### 9.5 Confidence buckets

| Confidence | Behavior |
|---|---|
| ≥ 0.90 | Auto-stage into pending batch, green check, no interaction |
| 0.50 – 0.90 | Staged with top 3 candidate printings shown, needs a tap |
| < 0.50 | Photo shown, text-search box prefilled with whatever was extracted |
| failed | Retake prompt with the reason from `notes` |

### 9.6 What NOT to infer from the photo

**Condition** — don't attempt it. Grading wear from a phone photo is unreliable, and condition is the multiplier on every fair value in the system (§7.3). Instead: a batch-level condition default set once before scanning a stack, with a per-card override in review. He's holding the card; he knows.

**Value** — never let the model emit a price. Prices come from `cardwatch-card-prices`, always.

**Foil/holo** — treat `foil_visible` as a weak hint only; glare/lighting make it unreliable both ways. If the catalog shows both a foil and non-foil printing, ask (default non-foil).

### 9.7 Per-game notes

- **Magic (2015+)** — bottom-left prints collector number, set code, language, artist. Cleanest case; tier 2 hits nearly always. Pre-2015 has no collector number — name + set symbol + artist fallback.
- **Pokémon** — card number is readable text, but the set symbol is a *graphic*, not text — don't ask the model to name it. Modern cards print a set code near the number.
- **Yu-Gi-Oh** — set code like `LOB-EN001` at upper right of the art. Effectively a barcode.
- **Graded slabs** — counterintuitively the easiest case. High-contrast printed label text with a cert number that resolves exactly. PSA publishes a cert lookup — use it to confirm the grade rather than trusting OCR.

### 9.8 Failure handling

| Failure | Handling |
|---|---|
| Glare over the bottom margin | Most common. `notes` says so → retake prompt naming the problem |
| Card in a sleeve/toploader | Usually still readable, no special handling |
| Back of card photographed | `side: "back"` → "flip it over" prompt |
| Multiple cards in frame | Instruct one per photo; null `name` + poor `legibility` → retake |
| Nothing legible after two tries | Text-search fallback — he types "zard base set", picks from the grid. Never a dead end |

Store raw model JSON in `scans.vlm_raw`. Improve the prompt later, reprocess old failures without re-photographing.

### 9.9 Batch flow

Design for a stack, not a card:

```
[Set batch defaults: game, condition, language]
        ↓
  capture → queue → capture → queue → capture ...     (never blocks)
        ↓                    (background: extract + resolve per image)
  Review screen: grid of thumbnails + resolved names
    green = ready · amber = pick a printing · red = retake
        ↓
  [Confirm all] → collection_items rows created
```

Capture must never wait on inference — 30 cards in 90 seconds, deal with ambiguous ones after.

**Intra-batch dedupe:** same `card_id` resolves twice in one batch → offer to merge into `quantity: 2` instead of two rows.

### 9.10 Model choice

Swappable, same pattern as `PriceSource`:

```python
class VisionExtractor(Protocol):
    async def extract(self, image: bytes) -> ScanResult: ...
```

Anthropic API is the recommended default — simplest, no infra, volume is bursty and tiny (~1.5K tokens/image).

---

## 10. HTTP API

```
GET    /api/cards/search?q=&game=          → catalog search (proxied to PriceSource)
GET    /api/cards/{id}                     → card + price history

POST   /api/scan/batch                     → {game, default_condition} → {batch_id}
POST   /api/scan/batch/{bid}/image         → multipart image → {scan_id, status:'queued'}
GET    /api/scan/batch/{bid}               → all scans + resolution state (poll this)
POST   /api/scan/{id}/resolve              → {card_id, condition, finish, quantity}
POST   /api/scan/{id}/retake               → discard, keep the slot
POST   /api/scan/batch/{bid}/confirm       → creates collection_items for all resolved

GET    /api/collection                     → items + current value, joined
POST   /api/collection                     → add {card_id, condition, grade, qty, acquired_price}
PATCH  /api/collection/{id}
DELETE /api/collection/{id}
GET    /api/collection/summary             → total value, cost basis, delta, top movers

GET    /api/watches
POST   /api/watches                        → {card_id, kind, min_discount_pct, max_price}
PATCH  /api/watches/{id}
DELETE /api/watches/{id}

GET    /api/deals?status=open|dismissed    → newest first
POST   /api/deals/{id}/action              → {action: dismissed|bought|bad_match}
GET    /api/deals/review                   → 0.50–0.75 match queue
POST   /api/deals/review/{item_id}         → {card_id | null} teach the matcher

POST   /api/jobs/{job}/run                 → manual trigger, returns run_id
GET    /api/jobs/status                    → last run of each job + API calls used today
GET    /api/health
```

`POST /api/deals/{id}/action` with `bad_match` is your training signal — log title + reason, periodically review and add negative tokens.

---

## 11. Notifications

**SNS → Lambda → Discord webhook.** SNS gives pub/sub fan-out (and is the AWS exam topic); the Lambda subscriber does the actual Discord POST, so the rich embed (card image, price math) still renders. Telegram is an equally good alternative subscriber. Email/SMTP is explicitly avoided — it'll land in spam and he won't see it for hours.

Message content:

```
🔥 Ragavan, Nimble Pilferer (MH2 #138)
$42.00 + $1.50 ship = $43.50
Market: $68.00 (NM)  ·  36% below  ·  saves $24.50
Condition: LP (stated) · Seller 99.4% (2,341)
Confidence: high
→ [View on eBay]
```

Settings: quiet hours (default 22:00–08:00, queue instead of send), instant-vs-digest threshold, per-channel on/off. Webhook URL lives in SSM Parameter Store, never in DynamoDB.

---

## 12. UI

Five pages, server-rendered HTML shells + `fetch()` for data. No SPA router.

1. **Collection** — table: image, name, set, condition, qty, paid, current value, Δ. Sortable, filterable. Add-card flow: search → autocomplete → pick printing → set condition/qty/price.
2. **Scan** — mobile-first, the page he'll actually live in. Batch defaults up top, big capture button, thumbnail grid filling in with green/amber/red state. Amber opens a printing picker; red offers a retake. One "Confirm all" at the bottom.
3. **Deals** — desktop landing page. Card grid, newest first: photo, title, price math, confidence badge, Buy/Dismiss/Bad-match buttons. Tabs for `open`/`review queue`/`no comp`.
4. **Watchlist** — what's being swept, priority, last swept, results count. Inline per-card threshold override.
5. **Status** — job runs, API calls used today vs. budget, price data freshness, error log. You'll live on this page the first month.

Keep CSS in one file. Use `<dialog>` for modals. No component library.

---

## 13. Testing expectations

- pytest for everything pure: parser (fixture-heavy), deal rule, rolling-average/value math
- Record/replay layer for eBay responses (write every response to `fixtures/ebay/{hash}.json`, read from there on replay) — build early, saves days
- Manual E2E per phase's acceptance criteria; keep a `TESTING.md` log of what was verified when
- Do not tune the matcher by hitting the live API — burns rate limit and gives no regression test

## 14. Configuration (SSM Parameter Store)

```
EBAY_CLIENT_ID
EBAY_CLIENT_SECRET
EBAY_MARKETPLACE=EBAY_US
PRICE_SOURCE=scryfall
PRICE_SOURCE_KEY
VISION_PROVIDER=anthropic
VISION_MODEL
SCAN_MAX_EDGE_PX=1400
SCAN_AUTO_ACCEPT_CONFIDENCE=0.90
DISCORD_WEBHOOK_URL
SWEEP_INTERVAL_MINUTES=45
DAILY_API_CALL_BUDGET=4500
MIN_DISCOUNT_PCT=0.30
MIN_SAVINGS_USD=5.00
MIN_CARD_VALUE=8.00
MIN_MATCH_SCORE=0.75
QUIET_HOURS=22-08
```

## 15. Open decisions

1. ~~Which game?~~ **Resolved: sports cards.** Grade-handling (§7.3) is the centerpiece, not an edge case. No free grade-specific price API exists (§5.2) — fair value is self-sourced from our own eBay sweeps instead of an external `PriceSource.get_prices()`. Catalog-metadata source (name/set/number, no price) still needs picking in Phase 1 — hand-seeded CSV is the fallback.
2. **Raw vs. graded scope.** *Scanning* slabs is easy (clean printed cert number, §9.7) — let them into the collection day one. *Pricing* them is hard — v1 keeps graded listings out of the deal engine, routed to `no_comp`, displayed but never alerted.
3. **Auctions.** v1 is BIN-only. Auctions need end-time-aware logic (only "cheap" in final minutes) plus separate polling cadence. Defer to v2.
4. **Watch scope.** Watching the entire collection burns API budget on $1 commons. Recommend: auto-watch fair value ≥ $15, plus manual wishlist.
5. **Hosting exposure.** Cognito-gated is the plan (§9's dashboard); confirm security group locks SSH to your IP only.

## 16. Known risks

| Risk | Mitigation |
|---|---|
| eBay tightens Browse API access | Adapter boundary — the deal engine doesn't know where listings come from |
| No external price API exists / a paid one shuts down | Fair value is already self-sourced from our own eBay data (§5.2) — nothing to lose if a paid source never gets added |
| Self-sourced fair value too noisy (active-listing prices, not sold prices) | Condition/grade parsing (§7.3) carries more weight; require ≥3 comps before trusting a card's average (already the deal-engine rule, §8); v2 upgrade path is SportsCardsPro's paid API behind the same table shape |
| False positive flood kills trust in alerts | Start thresholds conservative (40% discount, $10 savings), loosen after tuning |
| Rate limit exhaustion mid-sweep | Budget tracking + priority tiers + hard stop at 90% |
| Condition misparse causes bad buys | Default-to-LP assumption; parsed condition shown prominently on the alert |
| Scan resolves to the wrong printing | Transcription-not-identification rule (§9.1); tiered confidence; auto-accept only at exact-key tiers |
| Silent scan errors corrupt the collection | `vlm_raw` retained; every scan links to its `collection_item_id`, traceable back to a photo |
| Vision costs creep up | Bursty, low volume; client-side downscale caps tokens/image |
| DynamoDB no-join overhead | App-level fan-out reads accepted as a deliberate exam-topic tradeoff (§6) |
| AWS spend creep | Billing alarm at $5 (Phase 0); target stays under $10/mo |

## 17. Links

- `docs/00-overview.md` — phase breakdown this spec maps to
