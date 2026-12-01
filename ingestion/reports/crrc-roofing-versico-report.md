# Ingestion Verification Report: `crrc-roofing-versico`

- **Status:** PASSED
- **Mapping Spec:** `crrc-roofing-versico-v1`
- **Target Design:** `envelope.roofing.membrane`
- **Generated At:** `2026-12-01T22:08:41.025941+00:00`

## Row Accounting
- Bronze rows: `22`
- Silver rows: `22` (`bronze_equals_silver=True`)
- Gold mapped rows: `19`
- Quarantined rows: `3`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `21` (`coverage_pct=100.0%`)
- Mapped: `2`
- Ignored (with reason): `3`
- Unmapped residual (retained in Silver): `16`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `CRRC Rated Roof Products Directory`
- Silver extracted SKUs: `22` | Ingested SKUs: `19` | Quarantined SKUs: `3`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
