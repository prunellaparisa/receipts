---
id: rb-003
title: "Runbook: incident severity levels and on-call"
url: https://wiki.yap.internal/eng/incident-severity
access: staff
category: engineering
updated: 2026-09-18
---
# Runbook: incident severity levels and on-call

**Staff only.**

| Sev | Example | Response |
|---|---|---|
| SEV1 | Login or feed down for > 5% of users; data leak; payments double-charging | Page on-call + incident commander immediately. Status page update within 15 min. Exec update every 30 min |
| SEV2 | One feature down (e.g. uploads failing, Yap Eats tracking broken) | Page on-call. Status page within 30 min |
| SEV3 | Degraded performance, workaround exists | Ticket, fix during business hours |

**Mitigate first, debug second.** Roll back the last deploy or flip the feature flag before hunting the root cause.

Every SEV1 and SEV2 gets a blameless postmortem within 5 business days.

On-call rotation is weekly, handover Mondays 10am Sydney time. Escalation path: primary on-call -> secondary on-call (after 10 min) -> engineering manager (after 20 min).
