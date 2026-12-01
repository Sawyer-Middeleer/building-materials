# Ingestion Verification Report: `energystar-furnace-carrier-2026-12-01`

- **Status:** PASSED
- **Mapping Spec:** `energystar-furnace-carrier-v1`
- **Target Design:** `mep.hvac.furnace`
- **Generated At:** `2026-12-01T22:49:32.243393+00:00`

## Row Accounting
- Bronze rows: `149`
- Silver rows: `149` (`bronze_equals_silver=True`)
- Gold mapped rows: `149`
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
- Silver extracted SKUs: `149` | Ingested SKUs: `149` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
