# Ingestion Verification Report: `crrc-roofing-duro-last`

- **Status:** PASSED
- **Mapping Spec:** `crrc-roofing-duro-last-v1`
- **Target Design:** `envelope.roofing.membrane`
- **Generated At:** `2026-12-01T22:08:32.303813+00:00`

## Row Accounting
- Bronze rows: `27`
- Silver rows: `27` (`bronze_equals_silver=True`)
- Gold mapped rows: `26`
- Quarantined rows: `1`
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
- Silver extracted SKUs: `27` | Ingested SKUs: `26` | Quarantined SKUs: `1`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
