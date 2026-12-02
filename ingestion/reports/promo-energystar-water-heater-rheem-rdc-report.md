# Ingestion Verification Report: `energystar-water-heater-rheem`

- **Status:** PASSED
- **Mapping Spec:** `promo-energystar-water-heater-rheem-rdc-v1`
- **Target Design:** `mep.plumbing.water-heater`
- **Generated At:** `2026-12-02T00:11:21.045373+00:00`

## Row Accounting
- Bronze rows: `236`
- Silver rows: `236` (`bronze_equals_silver=True`)
- Gold mapped rows: `17`
- Quarantined rows: `219`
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
- Peer outliers (review flags): `17`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Water Heaters (data.energystar.gov / pbpq-swnu)`
- Silver extracted SKUs: `236` | Ingested SKUs: `17` | Quarantined SKUs: `219`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
