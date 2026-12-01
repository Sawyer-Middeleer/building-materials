# Ingestion Verification Report: `epd-steel-framing-arcelormittal`

- **Status:** PASSED
- **Mapping Spec:** `epd-steel-framing-arcelormittal-v1`
- **Target Design:** `envelope.walls.steel-framing`
- **Generated At:** `2026-12-01T21:43:37.902720+00:00`

## Row Accounting
- Bronze rows: `6`
- Silver rows: `6` (`bronze_equals_silver=True`)
- Gold mapped rows: `4`
- Quarantined rows: `2`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `39` (`coverage_pct=100.0%`)
- Mapped: `4`
- Ignored (with reason): `0`
- Unmapped residual (retained in Silver): `35`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `1`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD International (Environdec)`
- Silver extracted SKUs: `6` | Ingested SKUs: `4` | Quarantined SKUs: `2`

## 3-Hop Spot Checks
- Sampled: `4` | Passed: `True`
