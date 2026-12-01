# Ingestion Verification Report: `energystar-water-heater-ao-smith`

- **Status:** PASSED
- **Mapping Spec:** `energystar-water-heater-ao-smith-v1`
- **Target Design:** `mep.plumbing.water-heater`
- **Generated At:** `2026-12-01T22:51:05.766319+00:00`

## Row Accounting
- Bronze rows: `144`
- Silver rows: `144` (`bronze_equals_silver=True`)
- Gold mapped rows: `138`
- Quarantined rows: `6`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `62` (`coverage_pct=100.0%`)
- Mapped: `6`
- Ignored (with reason): `5`
- Unmapped residual (retained in Silver): `51`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `17`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Water Heaters (data.energystar.gov / pbpq-swnu)`
- Silver extracted SKUs: `144` | Ingested SKUs: `138` | Quarantined SKUs: `6`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
