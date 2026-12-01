# Ingestion Verification Report: `nfrc-marvin-mar-n-375`

- **Status:** PASSED
- **Mapping Spec:** `nfrc-marvin-mar-n-375-v1`
- **Target Design:** `envelope.openings.window`
- **Generated At:** `2026-12-01T20:47:37.393819+00:00`

## Row Accounting
- Bronze rows: `132`
- Silver rows: `132` (`bronze_equals_silver=True`)
- Gold mapped rows: `132`
- Quarantined rows: `0`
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
- Peer outliers (review flags): `10`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `NFRC CPD`
- Silver extracted SKUs: `132` | Ingested SKUs: `132` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
