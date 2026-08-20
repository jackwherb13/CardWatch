# Phase 0 — Account hygiene

**Effort:** half a day
**AWS services:** IAM, billing/Cost Explorer, CloudWatch (billing alarm)

## Goal

A clean, secure AWS account with spend guardrails before any real infra goes up.

## Tasks

- [ ] Enable MFA on the root account; stop using root for anything after this
- [ ] Create an IAM admin user (or IAM Identity Center user) for daily use
- [ ] Create a billing alarm at $5/mo via CloudWatch (root account setting: enable billing alerts first)
- [ ] Set a budget in AWS Budgets/Cost Explorer with an email alert
- [ ] Create the base IAM policy structure you'll attach roles to later (no roles yet — just decide naming convention, e.g. `cardwatch-<component>-role`)

## Acceptance criteria

- Billing alarm email received (test by temporarily lowering the threshold to $0.01 and confirm it fires, then reset)
- Root account has MFA; no root usage after this phase
- Can log in and operate entirely as the IAM user

## Exam notes

- Root user vs. IAM user/role — root should be used only for a handful of account-level tasks (billing, closing account)
- Billing alarms require enabling "Receive Billing Alerts" in account settings before CloudWatch can see billing metrics
- AWS Budgets vs. CloudWatch billing alarms — Budgets is more flexible (forecasted spend, multiple thresholds), billing alarm is simpler/older
