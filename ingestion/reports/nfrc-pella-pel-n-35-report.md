# Ingestion Verification Report: `nfrc-pella-pel-n-35`

- **Status:** PASSED
- **Mapping Spec:** `nfrc-pella-pel-n-35-v1`
- **Target Design:** `envelope.openings.window`
- **Generated At:** `2026-12-01T20:47:30.039139+00:00`

## Row Accounting
- Bronze rows: `108`
- Silver rows: `108` (`bronze_equals_silver=True`)
- Gold mapped rows: `108`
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
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{'airInfiltration': 108}`

## Denominator Coverage
- Registry: `NFRC CPD`
- Silver extracted SKUs: `108` | Ingested SKUs: `108` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
