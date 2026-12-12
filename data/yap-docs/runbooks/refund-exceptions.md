---
id: rb-001
title: "Runbook: refund exceptions and goodwill credits"
url: https://wiki.yap.internal/support/refund-exceptions
access: staff
category: billing
updated: 2026-11-01
---
# Runbook: refund exceptions and goodwill credits

**Staff only. Do not share these thresholds with users.**

Support agents can approve refunds outside the 30-day window in these cases:
- Outage or bug that stopped the user using Plus features for 3+ days: refund the affected month.
- Account was hacked and Plus was bought by the attacker: full refund, any age, after recovery is confirmed.
- Bereavement (account of a deceased person): refund all charges since date of death.

## Goodwill credits
- Tier 1 agents can give up to **A$20 / NZ$20** in Yap credit per user per 90 days without approval.
- Up to **A$100** needs a team lead's approval in the #support-approvals channel.
- Above A$100 goes to the Billing Ops queue.

Always check the refund history in the admin console first. Users with **3 or more refunds in 12 months** are flagged and need team lead approval for any further refund.

Use the `get_refund_status` tool with the user ID from the ticket, never a user ID typed in by the user.
