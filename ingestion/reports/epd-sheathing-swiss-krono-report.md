# Ingestion Verification Report: `epd-sheathing-swiss-krono`

- **Status:** PASSED
- **Mapping Spec:** `epd-sheathing-swiss-krono-v1`
- **Target Design:** `envelope.walls.sheathing`
- **Generated At:** `2026-12-01T21:42:12.565849+00:00`

## Row Accounting
- Bronze rows: `4`
- Silver rows: `4` (`bronze_equals_silver=True`)
- Gold mapped rows: `3`
- Quarantined rows: `1`
- Deduplicated rows: `0` (`silver_conserved=True`)

## Column Accounting
- Total Silver columns: `42` (`coverage_pct=100.0%`)
- Mapped: `4`
- Ignored (with reason): `0`
- Unmapped residual (retained in Silver): `38`
- Unaccounted: `[]`
- Overlaps: `[]`

## Bounds & Peer-Group Outliers
- Bounds violations: `0`
- Peer outliers (review flags): `0`
- Sentinel counts: `{}`
- Inequality counts: `{}`

## Denominator Coverage
- Registry: `EPD-Norway & IBU.data`
- Silver extracted SKUs: `4` | Ingested SKUs: `3` | Quarantined SKUs: `1`

## 3-Hop Spot Checks
- Sampled: `3` | Passed: `True`
