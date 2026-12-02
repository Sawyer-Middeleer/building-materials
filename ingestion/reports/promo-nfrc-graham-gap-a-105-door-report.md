# Ingestion Verification Report: `nfrc-graham-gap-a-104`

- **Status:** PASSED
- **Mapping Spec:** `promo-nfrc-graham-gap-a-105-door-v1`
- **Target Design:** `envelope.openings.glazed-door`
- **Generated At:** `2026-12-02T00:04:03.362569+00:00`

## Row Accounting
- Bronze rows: `63`
- Silver rows: `63` (`bronze_equals_silver=True`)
- Gold mapped rows: `14`
- Quarantined rows: `49`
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
- Peer outliers (review flags): `1`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `NFRC CPD`
- Silver extracted SKUs: `63` | Ingested SKUs: `14` | Quarantined SKUs: `49`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
