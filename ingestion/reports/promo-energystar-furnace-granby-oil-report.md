# Ingestion Verification Report: `energystar-furnace-york-2026-12-01`

- **Status:** PASSED
- **Mapping Spec:** `promo-energystar-furnace-granby-oil-v1`
- **Target Design:** `mep.hvac.furnace`
- **Generated At:** `2026-12-02T00:10:51.617258+00:00`

## Row Accounting
- Bronze rows: `105`
- Silver rows: `105` (`bronze_equals_silver=True`)
- Gold mapped rows: `30`
- Quarantined rows: `75`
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
- Peer outliers (review flags): `30`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ENERGY STAR Certified Furnaces (data.energystar.gov / i97v-e8au)`
- Silver extracted SKUs: `105` | Ingested SKUs: `30` | Quarantined SKUs: `75`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
