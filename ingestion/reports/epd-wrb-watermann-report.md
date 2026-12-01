# Ingestion Verification Report: `epd-wrb-watermann`

- **Status:** PASSED
- **Mapping Spec:** `epd-wrb-watermann-v1`
- **Target Design:** `envelope.walls.wrb`
- **Generated At:** `2026-12-01T21:42:35.810013+00:00`

## Row Accounting
- Bronze rows: `6`
- Silver rows: `6` (`bronze_equals_silver=True`)
- Gold mapped rows: `6`
- Quarantined rows: `0`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `39` (`coverage_pct=100.0%`)
- Mapped: `5`
- Ignored (with reason): `0`
- Unmapped residual (retained in Silver): `34`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `2`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD International (Environdec)`
- Silver extracted SKUs: `6` | Ingested SKUs: `6` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `6` | Passed: `True`
