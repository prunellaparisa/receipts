---
id: rb-008
title: "Runbook: API rate limits and bot defence"
url: https://wiki.yap.internal/eng/rate-limits
access: staff
category: engineering
updated: 2026-10-20
---
# Runbook: API rate limits and bot defence

**Staff only. Never publish these numbers.**

Default limits per account (token bucket, Redis):
- Follows: 200 per hour.
- DMs to non-followers: 50 per day.
- Login attempts: 5 per 15 minutes per account, 50 per hour per IP.
- Posts: 100 per day.

Hitting a limit returns E-4090 to the client.

The bot model scores every login (logistic regression on device, velocity and network features). Score >= 0.7 shows a human check; >= 0.95 blocks and alerts. Thresholds are reviewed weekly against confirmed bans.

Allowlisting a partner app requires a security review ticket.
