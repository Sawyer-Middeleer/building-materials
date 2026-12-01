# Ingestion Verification Report: `epd-continuous-insulation-ursa`

- **Status:** PASSED
- **Mapping Spec:** `epd-continuous-insulation-ursa-v1`
- **Target Design:** `envelope.walls.continuous-insulation`
- **Generated At:** `2026-12-01T21:41:41.283322+00:00`

## Row Accounting
- Bronze rows: `8`
- Silver rows: `8` (`bronze_equals_silver=True`)
- Gold mapped rows: `7`
- Quarantined rows: `1`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `40` (`coverage_pct=100.0%`)
- Mapped: `4`
- Ignored (with reason): `0`
- Unmapped residual (retained in Silver): `36`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD International (Environdec)`
- Silver extracted SKUs: `8` | Ingested SKUs: `7` | Quarantined SKUs: `1`

## 3-Hop Spot Checks
- Sampled: `7` | Passed: `True`
