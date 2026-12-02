# Ingestion Verification Report: `energystar-water-heater-ao-smith`

- **Status:** PASSED
- **Mapping Spec:** `promo-energystar-water-heater-ao-smith-rdc-v1`
- **Target Design:** `mep.plumbing.water-heater`
- **Generated At:** `2026-12-02T00:11:36.236529+00:00`

## Row Accounting
- Bronze rows: `144`
- Silver rows: `144` (`bronze_equals_silver=True`)
- Gold mapped rows: `6`
- Quarantined rows: `138`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `62` (`coverage_pct=100.0%`)
- Mapped: `5`
- Ignored (with reason): `5`
- Unmapped residual (retained in Silver): `52`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `3`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Water Heaters (data.energystar.gov / pbpq-swnu)`
- Silver extracted SKUs: `144` | Ingested SKUs: `6` | Quarantined SKUs: `138`

## 3-Hop Spot Checks
- Sampled: `6` | Passed: `True`
