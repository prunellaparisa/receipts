---
id: rb-006
title: "Runbook: verifying identity for account recovery"
url: https://wiki.yap.internal/support/account-recovery
access: staff
category: security
updated: 2026-10-28
---
# Runbook: verifying identity for account recovery

**Staff only.**

Never change the email, phone or password on an account based only on a chat or email claim. Social engineering is the number one way accounts get stolen.

Approve recovery only if one of these passes:
- Selfie video matches profile photos (automated match score >= 0.85, or manual review).
- Government ID matches the verified name (creator and verified accounts only).
- The user can log in from a device previously used on the account in the last 90 days.

If the account has a payout bank account, also require a match on the last 3 digits of that bank account.

Red flags: user is in a hurry, asks to "skip verification", or asks to change both email and phone at once. Escalate to the Account Security team.
