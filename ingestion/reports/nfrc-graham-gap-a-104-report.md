# Ingestion Verification Report: `nfrc-graham-gap-a-104`

- **Status:** PASSED
- **Mapping Spec:** `nfrc-graham-gap-a-104-v1`
- **Target Design:** `envelope.openings.window`
- **Generated At:** `2026-12-01T20:47:59.105465+00:00`

## Row Accounting
- Bronze rows: `63`
- Silver rows: `63` (`bronze_equals_silver=True`)
- Gold mapped rows: `49`
- Quarantined rows: `14`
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
- Inequality counts: `{'airInfiltration': 49}`

## Denominator Coverage
- Registry: `NFRC CPD`
- Silver extracted SKUs: `63` | Ingested SKUs: `49` | Quarantined SKUs: `14`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
