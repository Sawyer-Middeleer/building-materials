# Ingestion Verification Report: `energystar-heat-pump-trane-2026-12-01`

- **Status:** PASSED
- **Mapping Spec:** `promo-energystar-heat-pump-trane-packaged-v1`
- **Target Design:** `mep.hvac.heat-pump`
- **Generated At:** `2026-12-02T00:11:51.853614+00:00`

## Row Accounting
- Bronze rows: `150`
- Silver rows: `150` (`bronze_equals_silver=True`)
- Gold mapped rows: `6`
- Quarantined rows: `144`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `31` (`coverage_pct=100.0%`)
- Mapped: `9`
- Ignored (with reason): `3`
- Unmapped residual (retained in Silver): `19`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `3`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Heat Pumps (data.energystar.gov / 83eb-xbyy)`
- Silver extracted SKUs: `150` | Ingested SKUs: `6` | Quarantined SKUs: `144`

## 3-Hop Spot Checks
- Sampled: `6` | Passed: `True`
