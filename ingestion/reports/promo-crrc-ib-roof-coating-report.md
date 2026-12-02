# Ingestion Verification Report: `crrc-roofing-ib-roof`

- **Status:** PASSED
- **Mapping Spec:** `promo-crrc-ib-roof-coating-v1`
- **Target Design:** `envelope.roofing.coating`
- **Generated At:** `2026-12-02T00:10:05.928636+00:00`

## Row Accounting
- Bronze rows: `20`
- Silver rows: `20` (`bronze_equals_silver=True`)
- Gold mapped rows: `8`
- Quarantined rows: `12`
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
- Peer outliers (review flags): `1`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `CRRC Rated Roof Products Directory`
- Silver extracted SKUs: `20` | Ingested SKUs: `8` | Quarantined SKUs: `12`

## 3-Hop Spot Checks
- Sampled: `8` | Passed: `True`
