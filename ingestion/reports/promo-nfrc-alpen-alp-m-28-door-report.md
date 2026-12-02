# Ingestion Verification Report: `nfrc-alpen-pilot`

- **Status:** PASSED
- **Mapping Spec:** `promo-nfrc-alpen-alp-m-28-door-v1`
- **Target Design:** `envelope.openings.glazed-door`
- **Generated At:** `2026-12-02T00:03:43.361355+00:00`

## Row Accounting
- Bronze rows: `118`
- Silver rows: `118` (`bronze_equals_silver=True`)
- Gold mapped rows: `25`
- Quarantined rows: `93`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `9` (`coverage_pct=100.0%`)
- Mapped: `5`
- Ignored (with reason): `0`
- Unmapped residual (retained in Silver): `4`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `2`
- Sentinel counts: `{}`
- Inequality counts: `{'airInfiltration': 25}`

## Denominator Coverage
- Registry: `NFRC CPD`
- Silver extracted SKUs: `118` | Ingested SKUs: `25` | Quarantined SKUs: `93`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
