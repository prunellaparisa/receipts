---
id: rb-004
title: "Runbook: Ask Yap Help index rebuilds and rollback"
url: https://wiki.yap.internal/eng/ask-yap-help-index
access: staff
category: engineering
updated: 2026-11-15
---
# Runbook: Ask Yap Help index rebuilds and rollback

**Staff only.**

The Ask Yap Help assistant searches a versioned vector index. Production reads through the alias `help-index-live`.

## Nightly rebuild
- Runs at 2am Sydney time. Re-ingests docs changed in the last 24 h, upserting chunks by doc ID.
- After the rebuild, the golden eval set runs. If recall@5 drops more than **3 points** versus the live index, the alias is NOT switched and on-call is alerted.

## Rolling back
Point `help-index-live` at the previous version in the index admin page. Takes effect within 1 minute. Then clear the answer cache, or users will keep getting cached answers for up to the cache TTL (6 hours).

## Wrong answer reported
1. Find the cited chunk in the trace.
2. Check if the source doc is outdated or if an archived doc was ingested by mistake (archived docs should be excluded at ingest).
3. Fix the doc, trigger a single-doc re-ingest, clear cache.
