# Ingestion Verification Report: `epd-concrete-cemex`

- **Status:** PASSED
- **Mapping Spec:** `epd-concrete-cemex-v1`
- **Target Design:** `substructure.foundations.concrete`
- **Generated At:** `2026-12-01T21:44:39.835673+00:00`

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
- Peer outliers (review flags): `3`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD International (Environdec)`
- Silver extracted SKUs: `5` | Ingested SKUs: `3` | Quarantined SKUs: `2`

## 3-Hop Spot Checks
- Sampled: `3` | Passed: `True`
