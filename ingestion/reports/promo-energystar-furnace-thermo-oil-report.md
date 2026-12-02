# Ingestion Verification Report: `energystar-furnace-york-2026-12-01`

- **Status:** PASSED
- **Mapping Spec:** `promo-energystar-furnace-thermo-oil-v1`
- **Target Design:** `mep.hvac.furnace`
- **Generated At:** `2026-12-02T00:11:06.175932+00:00`

## Row Accounting
- Bronze rows: `105`
- Silver rows: `105` (`bronze_equals_silver=True`)
- Gold mapped rows: `13`
- Quarantined rows: `92`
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
- Peer outliers (review flags): `13`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Furnaces (data.energystar.gov / i97v-e8au)`
- Silver extracted SKUs: `105` | Ingested SKUs: `13` | Quarantined SKUs: `92`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
