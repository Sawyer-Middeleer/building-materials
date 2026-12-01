# Ingestion Verification Report: `epd-cavity-insulation-knauf-insulation`

- **Status:** PASSED
- **Mapping Spec:** `epd-cavity-insulation-knauf-insulation-v1`
- **Target Design:** `envelope.walls.cavity-insulation`
- **Generated At:** `2026-12-01T21:41:56.922993+00:00`

## Row Accounting
- Bronze rows: `12`
- Silver rows: `12` (`bronze_equals_silver=True`)
- Gold mapped rows: `12`
- Quarantined rows: `0`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `40` (`coverage_pct=100.0%`)
- Mapped: `3`
- Ignored (with reason): `0`
- Unmapped residual (retained in Silver): `37`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD International (Environdec)`
- Silver extracted SKUs: `12` | Ingested SKUs: `12` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
