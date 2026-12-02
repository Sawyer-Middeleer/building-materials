# Ingestion Verification Report: `crrc-roofing-elevate`

- **Status:** PASSED
- **Mapping Spec:** `promo-crrc-elevate-metal-panel-v1`
- **Target Design:** `envelope.roofing.metal-panel`
- **Generated At:** `2026-12-02T00:09:51.116637+00:00`

## Row Accounting
- Bronze rows: `106`
- Silver rows: `106` (`bronze_equals_silver=True`)
- Gold mapped rows: `19`
- Quarantined rows: `87`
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
- Peer outliers (review flags): `6`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `CRRC Rated Roof Products Directory`
- Silver extracted SKUs: `106` | Ingested SKUs: `19` | Quarantined SKUs: `87`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
