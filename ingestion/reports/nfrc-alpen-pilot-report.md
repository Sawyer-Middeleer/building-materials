# Ingestion Verification Report: `nfrc-alpen-pilot`

- **Status:** PASSED
- **Mapping Spec:** `nfrc-window-v1`
- **Target Design:** `envelope.openings.window`
- **Generated At:** `2026-12-01T19:33:57.626486+00:00`

## Row Accounting
- Bronze rows: `118`
- Silver rows: `118` (`bronze_equals_silver=True`)
- Gold mapped rows: `93`
- Quarantined rows: `25`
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
- Peer outliers (review flags): `1`
- Sentinel counts: `{}`
- Inequality counts: `{'airInfiltration': 93}`

## Denominator Coverage
- Registry: `NFRC CPD`
- Silver extracted SKUs: `118` | Ingested SKUs: `93` | Quarantined SKUs: `25`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
