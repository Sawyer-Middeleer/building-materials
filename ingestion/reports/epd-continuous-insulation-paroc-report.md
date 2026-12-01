# Ingestion Verification Report: `epd-continuous-insulation-paroc`

- **Status:** PASSED
- **Mapping Spec:** `epd-continuous-insulation-paroc-v1`
- **Target Design:** `envelope.walls.continuous-insulation`
- **Generated At:** `2026-12-01T21:41:48.995004+00:00`

## Row Accounting
- Bronze rows: `6`
- Silver rows: `6` (`bronze_equals_silver=True`)
- Gold mapped rows: `6`
- Quarantined rows: `0`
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
- Silver extracted SKUs: `6` | Ingested SKUs: `6` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `6` | Passed: `True`
