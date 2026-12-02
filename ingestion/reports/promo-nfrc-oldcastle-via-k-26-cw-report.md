# Ingestion Verification Report: `nfrc-oldcastle-via-k-90`

- **Status:** PASSED
- **Mapping Spec:** `promo-nfrc-oldcastle-via-k-26-cw-v1`
- **Target Design:** `envelope.openings.curtain-wall`
- **Generated At:** `2026-12-02T00:04:23.220426+00:00`

## Row Accounting
- Bronze rows: `59`
- Silver rows: `59` (`bronze_equals_silver=True`)
- Gold mapped rows: `25`
- Quarantined rows: `34`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `8` (`coverage_pct=100.0%`)
- Mapped: `5`
- Ignored (with reason): `0`
- Unmapped residual (retained in Silver): `3`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `4`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `NFRC CPD`
- Silver extracted SKUs: `59` | Ingested SKUs: `25` | Quarantined SKUs: `34`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
