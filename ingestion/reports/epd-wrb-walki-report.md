# Ingestion Verification Report: `epd-wrb-walki`

- **Status:** PASSED
- **Mapping Spec:** `epd-wrb-walki-v1`
- **Target Design:** `envelope.walls.wrb`
- **Generated At:** `2026-12-01T21:42:28.078565+00:00`

## Row Accounting
- Bronze rows: `14`
- Silver rows: `14` (`bronze_equals_silver=True`)
- Gold mapped rows: `13`
- Quarantined rows: `1`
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
- Silver extracted SKUs: `14` | Ingested SKUs: `13` | Quarantined SKUs: `1`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
