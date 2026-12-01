# Ingestion Verification Report: `energystar-water-heater-noritz`

- **Status:** PASSED
- **Mapping Spec:** `energystar-water-heater-noritz-v1`
- **Target Design:** `mep.plumbing.water-heater`
- **Generated At:** `2026-12-01T22:51:16.576307+00:00`

## Row Accounting
- Bronze rows: `26`
- Silver rows: `26` (`bronze_equals_silver=True`)
- Gold mapped rows: `26`
- Quarantined rows: `0`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `62` (`coverage_pct=100.0%`)
- Mapped: `7`
- Ignored (with reason): `5`
- Unmapped residual (retained in Silver): `50`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `2`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Water Heaters (data.energystar.gov / pbpq-swnu)`
- Silver extracted SKUs: `26` | Ingested SKUs: `26` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
