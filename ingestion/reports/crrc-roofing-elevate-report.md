# Ingestion Verification Report: `crrc-roofing-elevate`

- **Status:** PASSED
- **Mapping Spec:** `crrc-roofing-elevate-v1`
- **Target Design:** `envelope.roofing.membrane`
- **Generated At:** `2026-12-01T22:08:14.786327+00:00`

## Row Accounting
- Bronze rows: `106`
- Silver rows: `106` (`bronze_equals_silver=True`)
- Gold mapped rows: `35`
- Quarantined rows: `71`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `21` (`coverage_pct=100.0%`)
- Mapped: `3`
- Ignored (with reason): `3`
- Unmapped residual (retained in Silver): `15`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `2`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `CRRC Rated Roof Products Directory`
- Silver extracted SKUs: `106` | Ingested SKUs: `35` | Quarantined SKUs: `71`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
