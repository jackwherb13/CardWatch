# Phase 7 — Scheduler + notifier

**Effort:** ~1 weekend
**AWS services:** EventBridge, SNS, Lambda, SSM, CloudWatch

## Goal

First real alert lands on your brother's phone, unattended.

## Tasks

- [ ] EventBridge rule: `sweep-ebay` every N minutes (interval from spec §5.3's rate-budget table, based on watched-card count)
- [ ] Rate-budget tracking in `cardwatch-job-runs`: hard-stop at 90% of daily API call budget for the day
- [ ] Priority tiering: `watches.priority` — high-value cards swept every cycle, long tail every 4th cycle
- [ ] Create SNS topic `cardwatch-deals`
- [ ] `sweep-ebay`/deal engine publishes to SNS when a deal clears the confidence≥0.8 instant-alert threshold; batches 0.6–0.8 into a daily digest instead
- [ ] **Lambda `notify-discord`**, subscribed to the SNS topic — formats the message (card image, price math, confidence) and POSTs to the Discord webhook URL (read from SSM)
- [ ] Quiet hours (default 22:00–08:00): queue instead of send; a small EventBridge-scheduled Lambda flushes the queue at 08:00
- [ ] IAM: `notify-discord` role — SNS subscribe only, SSM read for the webhook URL, nothing else
- [ ] CloudWatch alarm: SNS publish failures or `notify-discord` errors

## Acceptance criteria

- Fully unattended: EventBridge fires the sweep, a genuine deal produces exactly one Discord message, no manual trigger involved
- A deal found at 23:00 doesn't arrive until 08:00 (quiet hours respected)
- API call budget never exceeds the configured daily cap

## Exam notes

- SNS topic → Lambda subscription — pub/sub fan-out; the topic doesn't know or care that the ultimate destination is Discord, not email/SMS
- EventBridge cron expression syntax, and multiple rules coexisting cleanly (sweep interval vs. quiet-hours flush)
