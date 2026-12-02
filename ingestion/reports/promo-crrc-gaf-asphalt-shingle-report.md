# Ingestion Verification Report: `crrc-roofing-gaf`

- **Status:** PASSED
- **Mapping Spec:** `promo-crrc-gaf-asphalt-shingle-v1`
- **Target Design:** `envelope.roofing.asphalt-shingle`
- **Generated At:** `2026-12-02T00:08:34.678900+00:00`

## Row Accounting
- Bronze rows: `89`
- Silver rows: `89` (`bronze_equals_silver=True`)
- Gold mapped rows: `16`
- Quarantined rows: `73`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `21` (`coverage_pct=100.0%`)
- Mapped: `3`
- Ignored (with reason): `3`
- Unmapped residual (retained in Silver): `15`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `1`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `CRRC Rated Roof Products Directory`
- Silver extracted SKUs: `89` | Ingested SKUs: `16` | Quarantined SKUs: `73`

## 3-Hop Spot Checks
- Sampled: `10` | Passed: `True`
