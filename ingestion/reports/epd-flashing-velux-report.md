# Ingestion Verification Report: `epd-flashing-velux`

- **Status:** PASSED
- **Mapping Spec:** `epd-flashing-velux-v1`
- **Target Design:** `envelope.openings.flashing`
- **Generated At:** `2026-12-01T21:42:51.549303+00:00`

## Row Accounting
- Bronze rows: `9`
- Silver rows: `9` (`bronze_equals_silver=True`)
- Gold mapped rows: `9`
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
- Peer outliers (review flags): `13`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `ÖKOBAUDAT (BMWSB)`
- Silver extracted SKUs: `9` | Ingested SKUs: `9` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `9` | Passed: `True`
