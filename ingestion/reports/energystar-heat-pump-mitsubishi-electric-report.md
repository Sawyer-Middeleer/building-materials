# Ingestion Verification Report: `energystar-heat-pump-mitsubishi-electric-2026-12-01`

- **Status:** PASSED
- **Mapping Spec:** `energystar-heat-pump-mitsubishi-electric-v1`
- **Target Design:** `mep.hvac.heat-pump`
- **Generated At:** `2026-12-01T22:52:43.023533+00:00`

## Row Accounting
- Bronze rows: `150`
- Silver rows: `150` (`bronze_equals_silver=True`)
- Gold mapped rows: `150`
- Quarantined rows: `0`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `30` (`coverage_pct=100.0%`)
- Mapped: `9`
- Ignored (with reason): `3`
- Unmapped residual (retained in Silver): `18`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `102`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Heat Pumps (data.energystar.gov / 83eb-xbyy)`
- Silver extracted SKUs: `150` | Ingested SKUs: `150` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
