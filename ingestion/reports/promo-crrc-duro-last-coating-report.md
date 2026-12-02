# Ingestion Verification Report: `crrc-roofing-duro-last`

- **Status:** PASSED
- **Mapping Spec:** `promo-crrc-duro-last-coating-v1`
- **Target Design:** `envelope.roofing.coating`
- **Generated At:** `2026-12-02T00:10:36.482811+00:00`

## Row Accounting
- Bronze rows: `27`
- Silver rows: `27` (`bronze_equals_silver=True`)
- Gold mapped rows: `1`
- Quarantined rows: `26`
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
- Silver extracted SKUs: `27` | Ingested SKUs: `1` | Quarantined SKUs: `26`

## 3-Hop Spot Checks
- Sampled: `1` | Passed: `True`
