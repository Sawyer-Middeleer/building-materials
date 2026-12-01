# Ingestion Verification Report: `nfrc-jeld-wen-jel-a-977`

- **Status:** PASSED
- **Mapping Spec:** `nfrc-jeld-wen-jel-a-977-v1`
- **Target Design:** `envelope.openings.window`
- **Generated At:** `2026-12-01T20:46:12.260985+00:00`

## Row Accounting
- Bronze rows: `200`
- Silver rows: `200` (`bronze_equals_silver=True`)
- Gold mapped rows: `200`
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
- Inequality counts: `{'airInfiltration': 200}`

## Denominator Coverage
- Registry: `NFRC CPD`
- Silver extracted SKUs: `200` | Ingested SKUs: `200` | Quarantined SKUs: `0`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
