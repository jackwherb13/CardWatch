# Phase 5 — Matcher / scorer

**Effort:** ~1 weekend, no AWS
**AWS services:** none (pure Python) — this is the Python-refresh core, do it properly

## Goal

50 real listing titles score correctly in a pytest run, entirely offline.

## Tasks

- [ ] Save ~200 real eBay listing titles to `tests/fixtures/titles.json`, hand-labeled with expected match/no-match and expected parsed fields
- [ ] `parse_title(title: str) -> ParsedCard` — extract name, set, collector number, finish/variant, grade (regex, spec §7.3)
- [ ] `match(parsed: ParsedCard, card: Card) -> float` — weighted scoring per spec §7.2 (name tokens 0.40, collector number 0.25, set 0.20, finish 0.15), hard-reject on negative tokens (lot, bundle, proxy, etc.)
- [ ] Condition/grade regex + normalization; unstated condition defaults to LP, not NM (spec §7.3 — kills a large share of false positives)
- [ ] pytest suite driven entirely by the fixture file — no network calls
- [ ] Manual review-queue logic: 0.50–0.75 → `status='review'`; <0.50 discard; ≥0.75 eligible

## Acceptance criteria

- ≥ 25/30 (or your target ratio against the full 200-title fixture set) score correctly in `pytest`
- Lot listings and wrong parallels are reliably rejected
- No live eBay calls anywhere in this phase's test run

## Exam notes

- None directly — this phase is deliberately AWS-free so the matcher can be tuned fast and cheap. Don't let infra creep in here.
