# Ingestion Verification Report: `energystar-furnace-lennox-2026-12-01`

- **Status:** PASSED
- **Mapping Spec:** `energystar-furnace-lennox-v1`
- **Target Design:** `mep.hvac.furnace`
- **Generated At:** `2026-12-01T22:49:41.769749+00:00`

## Row Accounting
- Bronze rows: `77`
- Silver rows: `77` (`bronze_equals_silver=True`)
- Gold mapped rows: `77`
- Quarantined rows: `0`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `13` (`coverage_pct=100.0%`)
- Mapped: `2`
- Ignored (with reason): `1`
- Unmapped residual (retained in Silver): `10`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Furnaces (data.energystar.gov / i97v-e8au)`
- Silver extracted SKUs: `77` | Ingested SKUs: `77` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
