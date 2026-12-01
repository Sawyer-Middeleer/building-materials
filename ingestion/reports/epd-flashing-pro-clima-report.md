# Ingestion Verification Report: `epd-flashing-pro-clima`

- **Status:** PASSED
- **Mapping Spec:** `epd-flashing-pro-clima-v1`
- **Target Design:** `envelope.openings.flashing`
- **Generated At:** `2026-12-01T21:42:43.704810+00:00`

## Row Accounting
- Bronze rows: `10`
- Silver rows: `10` (`bronze_equals_silver=True`)
- Gold mapped rows: `8`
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
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD International (Environdec)`
- Silver extracted SKUs: `10` | Ingested SKUs: `8` | Quarantined SKUs: `2`

## 3-Hop Spot Checks
- Sampled: `8` | Passed: `True`
