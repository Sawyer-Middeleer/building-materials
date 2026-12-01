# Ingestion Verification Report: `epd-roofing-sika`

- **Status:** PASSED
- **Mapping Spec:** `epd-roofing-sika-v1`
- **Target Design:** `envelope.roofing.membrane`
- **Generated At:** `2026-12-01T21:43:07.047066+00:00`

## Row Accounting
- Bronze rows: `5`
- Silver rows: `5` (`bronze_equals_silver=True`)
- Gold mapped rows: `3`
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
- Registry: `ÖKOBAUDAT (BMWSB)`
- Silver extracted SKUs: `5` | Ingested SKUs: `3` | Quarantined SKUs: `2`

## 3-Hop Spot Checks
- Sampled: `3` | Passed: `True`
