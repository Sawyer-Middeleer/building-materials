# Ingestion Verification Report: `epd-wood-framing-stora-enso`

- **Status:** PASSED
- **Mapping Spec:** `epd-wood-framing-stora-enso-v1`
- **Target Design:** `envelope.walls.wood-framing`
- **Generated At:** `2026-12-01T21:43:14.734211+00:00`

## Row Accounting
- Bronze rows: `10`
- Silver rows: `10` (`bronze_equals_silver=True`)
- Gold mapped rows: `6`
- Quarantined rows: `4`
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
- Peer outliers (review flags): `1`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD International (Environdec)`
- Silver extracted SKUs: `10` | Ingested SKUs: `6` | Quarantined SKUs: `4`

## 3-Hop Spot Checks
- Sampled: `6` | Passed: `True`
