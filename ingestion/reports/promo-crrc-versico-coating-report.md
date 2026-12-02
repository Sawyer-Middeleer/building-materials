# Ingestion Verification Report: `crrc-roofing-versico`

- **Status:** PASSED
- **Mapping Spec:** `promo-crrc-versico-coating-v1`
- **Target Design:** `envelope.roofing.coating`
- **Generated At:** `2026-12-02T00:10:21.406004+00:00`

## Row Accounting
- Bronze rows: `22`
- Silver rows: `22` (`bronze_equals_silver=True`)
- Gold mapped rows: `3`
- Quarantined rows: `19`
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
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `CRRC Rated Roof Products Directory`
- Silver extracted SKUs: `22` | Ingested SKUs: `3` | Quarantined SKUs: `19`

## 3-Hop Spot Checks
- Sampled: `3` | Passed: `True`
