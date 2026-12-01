# Ingestion Verification Report: `epd-cavity-insulation-isover`

- **Status:** PASSED
- **Mapping Spec:** `epd-cavity-insulation-isover-v1`
- **Target Design:** `envelope.walls.cavity-insulation`
- **Generated At:** `2026-12-01T21:42:04.750153+00:00`

## Row Accounting
- Bronze rows: `11`
- Silver rows: `11` (`bronze_equals_silver=True`)
- Gold mapped rows: `10`
- Quarantined rows: `1`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `39` (`coverage_pct=100.0%`)
- Mapped: `3`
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
- Registry: `EPD-Norway (EPD Norge)`
- Silver extracted SKUs: `11` | Ingested SKUs: `10` | Quarantined SKUs: `1`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
