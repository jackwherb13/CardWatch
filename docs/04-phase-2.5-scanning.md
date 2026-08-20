# Phase 2.5 — Photo scanning (S3 + Lambda + Vision API)

**Effort:** the biggest single feature; budget 1–2 weekends
**AWS services:** S3, Lambda, DynamoDB, IAM, CloudWatch

## Goal

He scans a stack of 20 cards on his phone and 17 land right without typing anything.

## Governing rule (from spec §9.1)

The vision model **transcribes** text printed on the card. It never identifies the card from memory. Extraction → catalog resolution are separate steps; a wrong guess at either poisons everything downstream.

## Tasks

- [ ] Client-side capture + downscale (`OffscreenCanvas`, longest edge 1400px, JPEG q=0.85) — plain HTML `<input type="file" capture="environment" multiple>`, no native app
- [ ] `POST /api/scan/batch` → `{game, default_condition}` → `{batch_id}` (EC2/FastAPI, writes to DynamoDB)
- [ ] `POST /api/scan/batch/{bid}/image` — EC2 receives the resized image, writes it to **S3** `scans/{batch_id}/{scan_id}.jpg`
- [ ] Create DynamoDB table `cardwatch-scans` — PK `scan_id`, GSI `batch_id`; fields per spec §9.10 (`status`, `vlm_raw`, `extracted_*`, `match_tier`, `confidence`, `candidate_card_ids`)
- [ ] **Lambda `scan-extractor`**, triggered on S3 `ObjectCreated` for `scans/` prefix:
  - Calls the Vision API (Anthropic) with the extraction prompt (spec §9.3)
  - Runs tiered catalog resolution (cert → set+number → fuzzy name, spec §9.4)
  - Writes result back to the `cardwatch-scans` item (status, confidence, candidates)
- [ ] `GET /api/scan/batch/{bid}` — poll endpoint, all scans + resolution state
- [ ] `POST /api/scan/{id}/resolve` / `retake` / `POST /api/scan/batch/{bid}/confirm` — confirm creates `collection_items` rows
- [ ] Scan page UI: batch defaults, capture grid, green/amber/red state, printing picker on amber
- [ ] S3 lifecycle: delete full-size original after confirm; keep only the 400px thumbnail
- [ ] IAM: `scan-extractor` Lambda role gets S3 read on `scans/`, DynamoDB write on `cardwatch-scans`, and Secrets/SSM read for the Anthropic API key — nothing else
- [ ] CloudWatch: alarm on `scan-extractor` error rate

## Acceptance criteria

- Photograph 20 real cards on a phone; capture never blocks on inference
- ≥17/20 resolve at ≥0.90 confidence (auto-staged, no interaction needed)
- Ambiguous/failed scans show the right UI bucket (amber picker, red retake) per spec §9.5
- Confirmed batch creates correct `collection_items` rows, including intra-batch dedupe (same card twice → `quantity: 2`)

## Exam notes

- S3 event notifications → Lambda — the second S3-triggers-Lambda pattern in this project (first was v0's comps upload); this phase is where you actually build it
- S3 lifecycle rules — transitioning/deleting the full-size originals is a direct exam topic
- Lambda execution role scoped to one prefix (`scans/`) — least privilege in practice, not just theory
