# Ingestion Verification Report: `epd-roofing-carlisle`

- **Status:** PASSED
- **Mapping Spec:** `epd-roofing-carlisle-v1`
- **Target Design:** `envelope.roofing.membrane`
- **Generated At:** `2026-12-01T21:42:59.301601+00:00`

## Row Accounting
- Bronze rows: `17`
- Silver rows: `17` (`bronze_equals_silver=True`)
- Gold mapped rows: `17`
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
- Peer outliers (review flags): `1`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD-Norway (EPD Norge)`
- Silver extracted SKUs: `17` | Ingested SKUs: `17` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
