# Ingestion Verification Report: `crrc-roofing-mule-hide`

- **Status:** PASSED
- **Mapping Spec:** `promo-crrc-mule-hide-coating-v1`
- **Target Design:** `envelope.roofing.coating`
- **Generated At:** `2026-12-02T00:08:49.730128+00:00`

## Row Accounting
- Bronze rows: `30`
- Silver rows: `30` (`bronze_equals_silver=True`)
- Gold mapped rows: `8`
- Quarantined rows: `22`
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
- Silver extracted SKUs: `30` | Ingested SKUs: `8` | Quarantined SKUs: `22`

## 3-Hop Spot Checks
- Sampled: `8` | Passed: `True`
