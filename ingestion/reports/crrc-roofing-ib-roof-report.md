# Ingestion Verification Report: `crrc-roofing-ib-roof`

- **Status:** PASSED
- **Mapping Spec:** `crrc-roofing-ib-roof-v1`
- **Target Design:** `envelope.roofing.membrane`
- **Generated At:** `2026-12-01T22:08:58.627648+00:00`

## Row Accounting
- Bronze rows: `20`
- Silver rows: `20` (`bronze_equals_silver=True`)
- Gold mapped rows: `12`
- Quarantined rows: `8`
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
- Silver extracted SKUs: `20` | Ingested SKUs: `12` | Quarantined SKUs: `8`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
