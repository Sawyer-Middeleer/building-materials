# Ingestion Verification Report: `hpd-envelope-chemistry`

- **Status:** PASSED
- **Adapter:** `ingestion/adapters/hpd_repo.py`
- **Generated At:** `2026-12-01T22:10:54.904274+00:00`

## Row & Quarantine Accounting
- Bronze HPD PDFs: `12` (`bronze_equals_silver=True`)
- Silver substance rows: `96`
- CAS-verified rows: `73` (`56` unique valid CAS RNs)
- Quarantined rows: `23` (`silver_conserved=True`, reasons: `{'missing-required-identity-or-provenance': 23}`)

## Column Accounting
- Total Silver columns: `25` (`coverage_pct=100.0%`)

## Bronze Integrity, Hop-3 PDF Verification & Gold CAS Checks
- Archived Bronze sources verified (`<= 32 MiB`, SHA-256 matched): `13` HPD + `10` PubChem (`0` errors)
- Hop-3 PDF page-bound CAS token verification: `73/73` passed (`0` failures)
- Gold `chemicalEntity` corpus: `53` entities, all valid & unique CAS RNs (`0` issues), `0` atomic material/chemical gaps

## Registry Denominator
- Registry: `HPD Collaborative Public Repository` (`source.hpd.repository-denominator-2026-12-01`)
- Indexed HPDs: `19082` (`16951` Published)
