# Ingestion Verification Report: `crrc-roofing-elevate`

- **Status:** PASSED
- **Mapping Spec:** `promo-crrc-elevate-asphaltic-membrane-v1`
- **Target Design:** `envelope.roofing.asphaltic-membrane`
- **Generated At:** `2026-12-02T00:09:35.276361+00:00`

## Row Accounting
- Bronze rows: `106`
- Silver rows: `106` (`bronze_equals_silver=True`)
- Gold mapped rows: `20`
- Quarantined rows: `86`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `21` (`coverage_pct=100.0%`)
- Mapped: `2`
- Ignored (with reason): `3`
- Unmapped residual (retained in Silver): `16`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `CRRC Rated Roof Products Directory`
- Silver extracted SKUs: `106` | Ingested SKUs: `20` | Quarantined SKUs: `86`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
