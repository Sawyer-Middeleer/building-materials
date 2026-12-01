# Ingestion Verification Report: `epd-gypsum-board-siniat`

- **Status:** PASSED
- **Mapping Spec:** `epd-gypsum-board-siniat-v1`
- **Target Design:** `interiors.walls.gypsum-board`
- **Generated At:** `2026-12-01T21:44:08.947091+00:00`

## Row Accounting
- Bronze rows: `8`
- Silver rows: `8` (`bronze_equals_silver=True`)
- Gold mapped rows: `6`
- Quarantined rows: `2`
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
- Peer outliers (review flags): `6`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD International (Environdec)`
- Silver extracted SKUs: `8` | Ingested SKUs: `6` | Quarantined SKUs: `2`

## 3-Hop Spot Checks
- Sampled: `6` | Passed: `True`
