# Ingestion Verification Report: `crrc-roofing-gaf`

- **Status:** PASSED
- **Mapping Spec:** `promo-crrc-gaf-asphaltic-membrane-v1`
- **Target Design:** `envelope.roofing.asphaltic-membrane`
- **Generated At:** `2026-12-02T00:08:00.419617+00:00`

## Row Accounting
- Bronze rows: `89`
- Silver rows: `89` (`bronze_equals_silver=True`)
- Gold mapped rows: `7`
- Quarantined rows: `82`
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
- Silver extracted SKUs: `89` | Ingested SKUs: `7` | Quarantined SKUs: `82`

## 3-Hop Spot Checks
- Sampled: `7` | Passed: `True`
