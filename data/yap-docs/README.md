# Yap docs corpus 🧾

The pretend knowledge base that Receipts answers from. Yap is a made-up social app (posts, DMs, Yap Plus, a Creator Program, Yap Eats delivery) in Australia and NZ.

- `help/`: 41 public help-centre articles (`access: public`)
- `runbooks/`: 8 staff-only internal runbooks (`access: staff`)

Every file starts with YAML front matter:

```yaml
id: help-022          # stable doc id, use it to upsert chunks
title: Refund policy
url: https://help.yap.app/billing/refunds   # made up; citations link to the file on GitHub (see api/ingest.py)
access: public        # public | staff, your permission filter
category: billing
updated: 2026-11-01
status: archived      # only on some docs 👀
```

Copy this whole folder into your repo as `data/yap-docs/`. Don't ingest this README.
