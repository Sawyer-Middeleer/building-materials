"""Minimal end-to-end tests for the Building Materials graph pipeline (per AGENTS.md)."""

import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from building_materials.server import make_server

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "building_materials", *map(str, args)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def minimal_pdf_bytes(text: str = "Table 1 Performance 0.25 12.4") -> bytes:
    """Construct a tiny, valid single-page PDF readable by pypdf."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


class BuildingMaterialsE2ETest(unittest.TestCase):
    def cli_json(self, *args) -> dict:
        proc = run_cli(*args)
        self.assertEqual(proc.returncode, 0, f"CLI failed for {args}:\n{proc.stderr}")
        return json.loads(proc.stdout)

    def test_real_corpus_build_audit_and_cli_queries(self):
        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "materials.db"
            built = self.cli_json("--db", db_path, "build")
            self.assertEqual(built["schemaVersion"], 2)
            self.assertGreater(built["nodes"], 60)

            validated = self.cli_json("validate")
            self.assertTrue(validated["valid"])

            audited = self.cli_json("--db", db_path, "audit")
            self.assertTrue(audited["ok"], audited)
            self.assertEqual(audited["summary"]["errors"], 0)

            parts = self.cli_json("--db", db_path, "parts", "envelope.openings.window")
            part_ids = {n["id"] for n in parts["nodes"]}
            self.assertTrue({"material.soda-lime-glass", "structure.amorphous-silicate-network", "chem.si"}.issubset(part_ids))

            trace = self.cli_json("--db", db_path, "trace", "envelope.openings.window")
            trace_ids = {n["id"] for n in trace["nodes"]}
            self.assertIn("process.fabrication.float-glass", trace_ids)

            used = self.cli_json("--db", db_path, "used-by", "material.soda-lime-glass")
            self.assertIn("envelope.openings.window.outer-pane", {n["id"] for n in used["nodes"]})

            compared = self.cli_json(
                "--db", db_path, "compare",
                "product.vitro.solarban-70.solargray-air",
                "product.vitro.solarban-70.solargray-argon",
            )
            self.assertEqual([m["id"] for m in compared["materials"]["onlyLeft"]], ["material.air-fill"])
            self.assertEqual([m["id"] for m in compared["materials"]["onlyRight"]], ["material.argon-fill"])
            u_row = next(f for f in compared["facts"] if f["property"] == "uFactor")
            self.assertEqual(u_row["left"]["quantity"]["value"], 0.28)
            self.assertEqual(u_row["right"]["quantity"]["value"], 0.24)
            self.assertEqual(u_row["right"]["siQuantity"]["unit"], "W/(m²·K)")

            win_cmp = self.cli_json(
                "--db", db_path, "compare",
                "product.winco.4410s.single-hung",
                "product.andersen.100.single-hung-smartsun",
                "--profile", "req.iecc.cz5.fenestration",
            )
            self.assertIn("material.aluminum-6063-t6", [m["id"] for m in win_cmp["materials"]["onlyLeft"]])
            self.assertIn("material.fibrex-composite", [m["id"] for m in win_cmp["materials"]["onlyRight"]])
            wu = next(f for f in win_cmp["facts"] if f["property"] == "uFactor")
            self.assertEqual(wu["leftBand"]["label"], "poor")
            self.assertEqual(wu["rightBand"]["label"], "high-performance")
            self.assertIsNotNone(wu["catalogStats"])
            self.assertGreaterEqual(wu["catalogStats"]["count"], 8)
            self.assertIn("operationType", win_cmp["parameters"]["right"])
            self.assertTrue(
                any(s["target"] == "material.portland-cement-mortar" for s in win_cmp["compatibility"]["left"]["incompatibleWith"])
            )
            prof_left_u = next(r for r in win_cmp["profileCheck"]["left"] if r["property"] == "uFactor")
            prof_right_u = next(r for r in win_cmp["profileCheck"]["right"] if r["property"] == "uFactor")
            self.assertEqual(prof_left_u["status"], "fail")
            self.assertEqual(prof_right_u["status"], "pass")

            search_punct = self.cli_json("--db", db_path, "search", "08 50 00")
            self.assertGreaterEqual(search_punct["total"], 1)

            explained = self.cli_json("--db", db_path, "explain", "uFactor")
            self.assertEqual(explained["guide"]["ucumUnit"], "W/(m2.K)")

            cited = self.cli_json("--db", db_path, "cite", u_row["right"]["id"])
            self.assertEqual(cited["evidence"][0]["locator"]["page"], 2)

            for tier in ("catalog", "assembly", "atomic"):
                g = self.cli_json("--db", db_path, "gaps", "--tier", tier)
                self.assertEqual(g["tier"], tier)
                non_profile_comp = [
                    item for item in g["gaps"]
                    if item["category"] == "composition" and not item["code"].startswith("profile-")
                ]
                self.assertEqual(non_profile_comp, [])
                self.assertEqual(g["summary"]["valueChain"], 0)

            andersen_atomic = self.cli_json("--db", db_path, "gaps", "product.andersen.100-series", "--tier", "atomic")
            self.assertEqual(andersen_atomic["summary"]["composition"], 0)
            self.assertEqual(andersen_atomic["summary"]["evidence"], 0)

    def test_authoring_roundtrip_and_negative_contracts(self):
        with TemporaryDirectory() as tmp:
            t = Path(tmp)
            data_dir = t / "data"
            assets_dir = t / "assets"
            db_path = t / "test.db"

            pdf1 = t / "epd.pdf"
            pdf1.write_bytes(minimal_pdf_bytes("Table 1 Performance 0.25 12.4 72.0"))
            pdf2 = t / "epd-modified.pdf"
            pdf2.write_bytes(minimal_pdf_bytes("Modified content"))

            imp1 = self.cli_json(
                "--data", data_dir, "--assets", assets_dir,
                "import-source", pdf1, "--id", "acme.epd-2026",
                "--url", "https://example.com/acme-epd.pdf", "--issuer", "Acme Corp",
            )
            self.assertEqual(imp1["status"], "created")
            self.assertTrue((data_dir / "sources" / "acme" / "epd-2026.yaml").is_file())

            # Slug immutability firewall
            bad_imp = run_cli(
                "--data", data_dir, "--assets", assets_dir,
                "import-source", pdf2, "--id", "acme.epd-2026",
                "--url", "https://example.com/acme-epd.pdf",
            )
            self.assertNotEqual(bad_imp.returncode, 0)

            (data_dir / "guides.yaml").write_text(
                """propertyGuides:
  uFactor: { title: U-Factor, summary: Thermal transmittance, ucumUnit: W/(m2.K) }
  gwp: { title: GWP, summary: Embodied carbon, ucumUnit: kg }
  tempered: { title: Tempered, summary: Safety tempered glass }
parameterGuides:
  thickness: { title: Thickness, shape: values, role: dimensional, unit: in, summary: Glass thickness }
interfaceGuides:
  glazing-pocket: { title: Glazing Pocket, summary: Sash rabbet interface }
""",
                encoding="utf-8",
            )
            (data_dir / "model.yaml").write_text(
                """defaults:
  basis: manufacturer-declared
  evidence:
    - source: source.acme.epd-2026
      locator: { page: 1, table: Table 1 }

entities:
  - id: actor.acme
    kind: actor
    label: Acme Glass Plant
  - id: chem.sio2
    kind: chemicalEntity
    label: Silicon dioxide
  - id: material.glass
    kind: material
    label: Float glass
    links:
      - predicate: hasComposition
        target: chem.sio2
        qualifiers:
          role: network former
          quantity: { min: 70.0, max: 72.0, unit: "%", basis: mass }
  - id: envelope.window.igu
    kind: referenceDesign
    label: Reference IGU
    expectedProfile:
      properties: [uFactor, gwp]
      parameters: [thickness]
      interfaces: [glazing-pocket]
      materialRoles: [glass]
  - id: product.acme.line
    kind: productModel
    label: Acme Glazing Line
    links:
      - { predicate: manufacturedBy, target: actor.acme }
      - { predicate: realizesDesign, target: envelope.window.igu }
    properties:
      - property: gwp
        scope: A1-A3
        geography: US-TX
        pcr: UL-Flat-Glass-2024
        validUntil: "2030-12-31"
        plantActor: actor.acme
        quantity: { value: 12.4, unit: "kg CO2e/m²", basis: "per m2 (6mm glass)" }
      - property: tempered
        value: true
    variantDefaults:
      links:
        - { predicate: realizesDesign, target: envelope.window.igu }
    variantsTable:
      csv: skus.csv
      idTemplate: "product.acme.line.{sku}"
      labelTemplate: "Acme {sku}"
      columns:
        u: { property: uFactor, unit: "Btu/(h·ft²·°F)", scope: center-of-glass }
""",
                encoding="utf-8",
            )
            (data_dir / "skus.csv").write_text("sku,u\nsku-a,0.25\nsku-b,0.20\n", encoding="utf-8")

            self.cli_json("--data", data_dir, "--assets", assets_dir, "--db", db_path, "build")
            facts = self.cli_json("--data", data_dir, "--assets", assets_dir, "--db", db_path, "facts", "product.acme.line.sku-a")
            by_prop = {s["property"]: s for s in facts["statements"]}
            self.assertIs(by_prop["tempered"]["value"], True)
            self.assertEqual(by_prop["gwp"]["geography"], "US-TX")
            self.assertEqual(by_prop["gwp"]["validUntil"], "2030-12-31")
            self.assertEqual(by_prop["gwp"]["plantActor"], "actor.acme")
            self.assertIn("inheritedFrom", by_prop["gwp"])
            self.assertEqual(by_prop["uFactor"]["siQuantity"]["unit"], "W/(m²·K)")

            # Auto-rebuild on YAML edit
            (data_dir / "skus.csv").write_text("sku,u\nsku-a,0.22\nsku-b,0.20\n", encoding="utf-8")
            facts_after = self.cli_json("--data", data_dir, "--assets", assets_dir, "--db", db_path, "facts", "product.acme.line.sku-a")
            u_after = next(s for s in facts_after["statements"] if s["property"] == "uFactor")
            self.assertEqual(u_after["quantity"]["value"], 0.22)

            # Fuzzy duplicate label warning in audit
            (data_dir / "dup-actor.yaml").write_text(
                """id: actor.acme-dup
kind: actor
label: Acme Glass Plant Inc.
""",
                encoding="utf-8",
            )
            dup_proc = run_cli("--data", data_dir, "--assets", assets_dir, "--db", db_path, "audit")
            dup_audit = json.loads(dup_proc.stdout)
            self.assertTrue(any(w["code"] == "possible-duplicate-label" for w in dup_audit["warnings"]), dup_audit)
            (data_dir / "dup-actor.yaml").unlink()

            # Negative contracts: duplicate unique external ID (CAS RN)
            (data_dir / "dup-cas.yaml").write_text(
                """entities:
  - id: chem.silica-a
    kind: chemicalEntity
    label: Silica A
    identifiers: [{namespace: cas, value: "7631-86-9"}]
  - id: chem.silica-b
    kind: chemicalEntity
    label: Silica B
    identifiers: [{namespace: cas, value: "7631-86-9"}]
""",
                encoding="utf-8",
            )
            bad_cas = run_cli("--data", data_dir, "validate")
            self.assertNotEqual(bad_cas.returncode, 0)
            self.assertIn("7631-86-9", bad_cas.stderr)
            (data_dir / "dup-cas.yaml").unlink()

            # Negative contracts: parameter missing evidence, unregistered parameter, and unregistered interface
            (data_dir / "bad-param-ev.yaml").write_text(
                "id: product.bad.paramev\nkind: productModel\nlabel: Bad Param Ev\nparameters:\n  operationType: [fixed]\n",
                encoding="utf-8",
            )
            bad_pe = run_cli("--data", data_dir, "validate")
            self.assertNotEqual(bad_pe.returncode, 0)
            self.assertIn("missing 'evidence'", bad_pe.stderr.lower())
            (data_dir / "bad-param-ev.yaml").unlink()

            (data_dir / "bad-param.yaml").write_text(
                "defaults:\n  evidence: [{source: source.acme.epd-2026, locator: {page: 1}}]\nid: product.bad.param\nkind: productModel\nlabel: Bad Param\nparameters:\n  bogusParam: [a]\n",
                encoding="utf-8",
            )
            bad_p = run_cli("--data", data_dir, "validate")
            self.assertNotEqual(bad_p.returncode, 0)
            self.assertIn("unregistered parameter", bad_p.stderr.lower())
            (data_dir / "bad-param.yaml").unlink()

            (data_dir / "bad-iface.yaml").write_text(
                """id: product.bad.iface
kind: productModel
label: Bad Interface
links:
  - predicate: compatibleWith
    target: envelope.window.igu
    basis: specification
    evidence: [{source: source.acme.epd-2026, locator: {page: 1}}]
    qualifiers: { interface: bogus-interface }
""",
                encoding="utf-8",
            )
            bad_i = run_cli("--data", data_dir, "validate")
            self.assertNotEqual(bad_i.returncode, 0)
            self.assertIn("unregistered qualifiers.interface", bad_i.stderr.lower())
            (data_dir / "bad-iface.yaml").unlink()

            # Negative contracts: unregistered statement property & missing expectedProfile on realized design
            (data_dir / "bad-prop.yaml").write_text(
                """id: product.bad.prop
kind: productModel
label: Bad Property
properties:
  - property: bogusMetric
    value: "42"
    basis: manufacturer-declared
    evidence: [{source: source.acme.epd-2026, locator: {page: 1}}]
""",
                encoding="utf-8",
            )
            bad_prop = run_cli("--data", data_dir, "validate")
            self.assertNotEqual(bad_prop.returncode, 0)
            self.assertIn("unregistered property", bad_prop.stderr.lower())
            (data_dir / "bad-prop.yaml").unlink()

            (data_dir / "bad-design.yaml").write_text(
                """entities:
  - id: envelope.unprofiled
    kind: referenceDesign
    label: Unprofiled Assembly
  - id: product.bad.realizes
    kind: productModel
    label: Unprofiled Product
    links:
      - predicate: realizesDesign
        target: envelope.unprofiled
        basis: specification
        evidence: [{source: source.acme.epd-2026, locator: {page: 1}}]
""",
                encoding="utf-8",
            )
            bad_rd = run_cli("--data", data_dir, "validate")
            self.assertNotEqual(bad_rd.returncode, 0)
            self.assertIn("expectedprofile", bad_rd.stderr.lower())
            (data_dir / "bad-design.yaml").unlink()

            # Negative contracts: bad EPD scope
            (data_dir / "bad.yaml").write_text(
                """id: product.bad
kind: productModel
label: Bad EPD
properties:
  - property: gwp
    scope: invalid-scope
    state: unknown
    basis: manufacturer-declared
    evidence: [{source: source.acme.epd-2026, locator: {page: 1}}]
""",
                encoding="utf-8",
            )
            bad = run_cli("--data", data_dir, "validate")
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("EN 15804", bad.stderr)

    def test_headless_json_http_api(self):
        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "api.db"
            self.cli_json("--db", db_path, "build")
            server = make_server(db_path, ROOT / ".materials", host="127.0.0.1", port=0)
            port = server.server_port
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def get_json(path: str):
                    with urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
                        return resp.status, json.loads(resp.read().decode("utf-8"))

                status, health = get_json("/api/health")
                self.assertEqual(status, 200)
                self.assertTrue(health["ok"])
                self.assertEqual(health["schemaVersion"], 2)

                _, page = get_json("/api/nodes?kind=productVariant&limit=2&offset=0")
                self.assertEqual(len(page["items"]), 2)
                self.assertGreaterEqual(page["total"], 18)
                self.assertTrue(page["hasMore"])

                _, stmts = get_json("/api/statements?property=uFactor&limit=5")
                self.assertEqual(len(stmts["items"]), 5)

                _, searched = get_json("/api/search?q=silicate")
                self.assertGreaterEqual(searched["total"], 1)

                _, facts = get_json("/api/nodes/product.vitro.solarban-70.solargray-argon/facts")
                u_stmt = next(s for s in facts["statements"] if s["property"] == "uFactor")

                _, cited = get_json(f"/api/statements/{u_stmt['id']}/cite")
                self.assertTrue(cited["evidence"][0]["webHref"].startswith("/assets/"))
                blob_url = cited["evidence"][0]["webHref"].split("#")[0]
                with urlopen(f"http://127.0.0.1:{port}{blob_url}", timeout=5) as blob_resp:
                    self.assertEqual(blob_resp.status, 200)
                    self.assertTrue(blob_resp.read(5).startswith(b"%PDF-"))

                _, compared = get_json(
                    "/api/compare?left=product.winco.4410s.single-hung&right=product.andersen.100.single-hung-smartsun&profile=req.iecc.cz5.fenestration"
                )
                self.assertIn("material.fibrex-composite", [m["id"] for m in compared["materials"]["onlyRight"]])
                u_cmp = next(f for f in compared["facts"] if f["property"] == "uFactor")
                self.assertEqual(u_cmp["leftBand"]["label"], "poor")
                self.assertEqual(u_cmp["rightBand"]["label"], "high-performance")
                self.assertIsNotNone(u_cmp["catalogStats"]["median"])
                self.assertIn("operationType", compared["parameters"]["right"])
                self.assertTrue(
                    any(s["target"] == "material.portland-cement-mortar" for s in compared["compatibility"]["left"]["incompatibleWith"])
                )
                right_u_check = next(r for r in compared["profileCheck"]["right"] if r["property"] == "uFactor")
                self.assertEqual(right_u_check["status"], "pass")

                _, gaps = get_json("/api/gaps?tier=catalog")
                self.assertEqual(gaps["tier"], "catalog")

                _, prop_guides = get_json("/api/guides/properties")
                self.assertIn("seer2", prop_guides["properties"])
                self.assertIn("uFactor", prop_guides["properties"])

                _, cat_sum = get_json("/api/catalog/summary")
                self.assertGreaterEqual(cat_sum["counts"]["realizedDesigns"], 20)
                self.assertGreaterEqual(len(cat_sum["products"]), 90)

                _, hp_vars = get_json("/api/nodes/mep.hvac.heat-pump/variants")
                self.assertGreaterEqual(len(hp_vars["variants"]), 400)
                self.assertIn("seer2", [p["key"] for p in hp_vars["properties"]])

                _, ing = get_json("/api/ingestion/overview")
                self.assertGreaterEqual(ing["summary"]["totalBatches"], 60)
                self.assertEqual(ing["summary"]["passedBatches"], ing["summary"]["totalBatches"])

                for bad_path, expected_code in [
                    ("/", 404),
                    ("/assets/../secret", 404),
                    ("/api/gaps?tier=bogus", 400),
                    ("/api/nodes?limit=9999", 400),
                    ("/api/compare?left=product.winco.4410s.single-hung&right=product.andersen.100.single-hung-smartsun&profile=actor.winco", 400),
                ]:
                    with self.assertRaises(HTTPError) as ctx:
                        urlopen(f"http://127.0.0.1:{port}{bad_path}", timeout=5)
                    self.assertEqual(ctx.exception.code, expected_code)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)

    def test_catalog_ingestion_silver_to_gold_quarantine_and_verify(self):
        with TemporaryDirectory() as tmp:
            t = Path(tmp)
            data_dir = t / "data"
            assets_dir = t / "assets"
            db_path = t / "ingest.db"
            silver_dir = t / "silver" / "batch-1"
            quarantine_dir = t / "quarantine" / "batch-1"
            out_prefix = t / "reports" / "batch-1"

            # 1. Bronze primary HTML capture archived via import-source
            html_rows = [
                ("CPD-001", "VC-1", "0.18", "0.25", "0.42", "0.2", "View"),
                ("CPD-002", "VC-2", "0.19", "0.26", "0.43", "&le; 0.3", "View"),
                ("CPD-003", "VC-3", "0.20", "-", "0.44", "0.2", "View"),
                ("CPD-004", "VC-4", "1.60", "0.30", "0.45", "0.2", "View"),
                ("CPD-005", "VC-5", "0.17", "0.24", "0.41", "0.2", "View"),
                ("CPD-DOOR", "VC-6", "0.25", "0.30", "0.40", "0.2", "View"),
                ("CPD-MISS", "VC-7", "-", "0.25", "0.40", "0.2", "View"),
                ("CPD-ZERO", "VC-8", "0.0", "0.25", "0.40", "0.2", "View"),
                ("CPD-001", "VC-9", "0.99", "0.25", "0.42", "0.2", "View"),
                ("EXIST-001", "VC-10", "0.22", "0.25", "0.42", "0.2", "View"),
                ("CPD-001", "VC-1", "0.18", "0.25", "0.42", "0.2", "View"),
            ]
            tr_html = "\n".join(
                f"<tr>{''.join(f'<td>{cell}</td>' for cell in row)}</tr>"
                for row in html_rows
            )
            html_file = t / "cpd.html"
            html_file.write_text(
                f"<html><body><table id='gvResults'>{tr_html}</table></body></html>",
                encoding="utf-8",
            )
            imp = self.cli_json(
                "--data", data_dir, "--assets", assets_dir,
                "import-source", html_file, "--id", "testreg.cpd-batch-1",
                "--url", "https://example.com/cpd.html", "--issuer", "Test Registry",
            )
            source_id = imp["source"]["id"]
            source_sha = imp["source"]["source"]["sha256"]
            saved_blob = Path(imp["savedPath"])

            # 2. Minimal Gold ontology & pre-existing colliding variant
            (data_dir / "guides.yaml").write_text(
                """propertyGuides:
  uFactor: { title: U-Factor, summary: Thermal transmittance, ucumUnit: W/(m2.K) }
  solarHeatGainCoefficient: { title: SHGC, summary: Solar heat gain, ucumUnit: "1" }
  visibleLightTransmittance: { title: VT, summary: Visible transmittance, ucumUnit: "1" }
  airInfiltration: { title: Air Leakage, summary: Air leakage, ucumUnit: L/(s.m2) }
parameterGuides:
  operationType: { title: Operation, shape: enum, role: performance, summary: Window operation }
interfaceGuides:
  rough-opening: { title: Rough Opening, summary: Frame opening }
""",
                encoding="utf-8",
            )
            (data_dir / "ontology.yaml").write_text(
                f"""defaults:
  basis: manufacturer-declared
  evidence:
    - source: {source_id}
      locator: {{ table: gvResults, section: Header }}
entities:
  - id: actor.testco
    kind: actor
    label: TestCo Manufacturing
  - id: material.fiberglass-pultruded
    kind: material
    label: Pultruded Fiberglass
  - id: envelope.openings.window
    kind: referenceDesign
    label: Reference Window
    expectedProfile:
      properties: [uFactor, solarHeatGainCoefficient, visibleLightTransmittance, airInfiltration]
      parameters: [operationType]
      interfaces: [rough-opening]
      materialRoles: [frame]
  - id: product.testco.existing
    kind: productModel
    label: Existing Window Model
    links:
      - {{ predicate: manufacturedBy, target: actor.testco }}
      - {{ predicate: realizesDesign, target: envelope.openings.window }}
  - id: product.testco.existing.sku1
    kind: productVariant
    label: Existing SKU
    identifiers:
      - {{ namespace: nfrc, value: EXIST-001 }}
    links:
      - {{ predicate: isVariantOf, target: product.testco.existing }}
      - {{ predicate: realizesDesign, target: envelope.openings.window }}
    properties:
      - property: uFactor
        scope: whole-window
        basis: simulated
        quantity: {{ value: 0.21, unit: "Btu/(h·ft²·°F)" }}
""",
                encoding="utf-8",
            )

            # 3. Silver manifest.json & records.jsonl (11 rows matching html_rows)
            silver_dir.mkdir(parents=True, exist_ok=True)
            cols = ["CPD #", "Vendor Code", "U-factor", "SHGC", "VT", "Air Leakage", "View"]
            manifest = {
                "batch_id": "test-batch-1",
                "created_at": "2026-12-01T18:00:00Z",
                "adapter": "tests/synthetic_adapter",
                "sources": [
                    {
                        "source_id": source_id,
                        "origin": "https://example.com/cpd.html",
                        "media_type": "text/html",
                        "sha256": source_sha,
                        "asset_path": str(saved_blob),
                        "row_count": len(html_rows),
                    }
                ],
                "columns": cols,
                "units": {"U-factor": "Btu/(h·ft²·°F)", "SHGC": "1", "VT": "1", "Air Leakage": "cfm/ft²"},
                "footnotes": ["'-' indicates uncertified value"],
                "denominator": {
                    "registry": "Test Registry",
                    "total_brands": 10,
                    "total_lines": 2,
                    "target_brand_lines": 1,
                    "total_certified_skus_in_scope": 5,
                },
            }
            (silver_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

            raw_records = [
                (1, "PRAW", "CPD-001", "VC-1", "0.18", "0.25", "0.42", "0.2", "View"),
                (2, "CA", "CPD-002", "VC-2", "0.19", "0.26", "0.43", "≤ 0.3", "View"),
                (3, "PRAW", "CPD-003", "VC-3", "0.20", "-", "0.44", "0.2", "View"),
                (4, "CA", "CPD-004", "VC-4", "1.60", "0.30", "0.45", "0.2", "View"),
                (5, "PRAW", "CPD-005", "VC-5", "0.17", "0.24", "0.41", "0.2", "View"),
                (6, "DDSG", "CPD-DOOR", "VC-6", "0.25", "0.30", "0.40", "0.2", "View"),
                (7, "PRAW", "CPD-MISS", "VC-7", "-", "0.25", "0.40", "0.2", "View"),
                (8, "PRAW", "CPD-ZERO", "VC-8", "0.0", "0.25", "0.40", "0.2", "View"),
                (9, "PRAW", "CPD-001", "VC-9", "0.99", "0.25", "0.42", "0.2", "View"),
                (10, "PRAW", "EXIST-001", "VC-10", "0.22", "0.25", "0.42", "0.2", "View"),
                (11, "PRAW", "CPD-001", "VC-1", "0.18", "0.25", "0.42", "0.2", "View"),
            ]
            with (silver_dir / "records.jsonl").open("w", encoding="utf-8") as handle:
                for row_num, op_type, cpd, vcode, uf, shgc, vt, air, view in raw_records:
                    rec = {
                        "source_id": source_id,
                        "source_sha256": source_sha,
                        "source_row": row_num,
                        "raw": {
                            "CPD #": cpd,
                            "Vendor Code": vcode,
                            "U-factor": uf,
                            "SHGC": shgc,
                            "VT": vt,
                            "Air Leakage": air,
                            "View": view,
                        },
                        "context": {"operator_type": op_type, "frame_material": "Fiberglass"},
                        "footnotes": [],
                    }
                    handle.write(json.dumps(rec, ensure_ascii=False) + "\n")

            mapping_path = t / "mapping.yaml"
            mapping_path.write_text(
                """schemaVersion: 1
specId: test-window-v1
targetDesign: envelope.openings.window

productModel:
  id: product.testco.alpha
  label: TestCo Alpha Window
  manufacturedBy: actor.testco
  masterformat: "08 53 13"
  uniformat2: B2020
  variantIdTemplate: "product.testco.alpha.{sku_slug}"
  variantLabelTemplate: "TestCo Alpha ({nfrc_id})"
  csvFile: alpha-skus.csv
  identifiers:
    - namespace: nfrc
      value: "{nfrc_id}"
  variantDefaults:
    defaults:
      basis: simulated
      scope: whole-window
      method: NFRC 100
    links:
      - predicate: realizesDesign
        target: envelope.openings.window

variantLinks:
  - predicate: madeOf
    target: "{frame_mat}"
    qualifiers: { role: frame }

derivedColumns:
  sku_slug:
    from: "CPD #"
    transforms: [strip, slugify]
  frame_mat:
    fromContext: frame_material
    valueMap:
      Fiberglass: material.fiberglass-pultruded

sourceRef:
  sourceIdColumn: source_id
  locatorTemplate:
    table: gvResults
    row: "{nfrc_id}"

columns:
  "CPD #":
    disposition: mapped
    target: identifier
    namespace: nfrc
    csvColumn: nfrc_id
    transforms: [strip]
  "Vendor Code":
    disposition: unmapped_residual
    reason: "Internal code retained in Silver."
  "View":
    disposition: ignored
    reason: "UI action column."
  "U-factor":
    disposition: mapped
    target: property
    property: uFactor
    csvColumn: u_factor
    unit: "Btu/(h·ft²·°F)"
    scope: whole-window
    basis: simulated
    method: NFRC 100
    transforms: [strip, sentinel_to_unknown, parse_float]
  "SHGC":
    disposition: mapped
    target: property
    property: solarHeatGainCoefficient
    csvColumn: shgc
    unit: "1"
    scope: whole-window
    basis: simulated
    method: NFRC 200
    transforms: [strip, sentinel_to_unknown, parse_float]
  "VT":
    disposition: mapped
    target: property
    property: visibleLightTransmittance
    csvColumn: vt
    unit: "1"
    scope: whole-window
    basis: simulated
    method: NFRC 200
    transforms: [strip, sentinel_to_unknown, parse_float]
  "Air Leakage":
    disposition: mapped
    target: property
    property: airInfiltration
    csvColumn: air_infiltration
    unit: "cfm/ft²"
    scope: whole-window
    basis: measured
    method: NFRC 400
    conditionsColumn: air_conditions
    transforms: [strip, sentinel_to_unknown, strip_inequality_with_condition, parse_float]

quarantineRules:
  contextPredicates:
    operator_type_not_in: ["PRAW", "CA"]
  requiredMetrics: ["U-factor"]
  sentinelToUnknownColumns: ["SHGC", "VT", "Air Leakage"]
  sentinelTokens: ["-", "N/A", "NA", "NR", "TBD"]
  deduplicateExactDuplicates: false

bounds:
  uFactor: { hardMin: 0.01, hardMax: 17.0, softMin: 0.45, softMax: 8.52, unit: "W/(m²·K)" }
  solarHeatGainCoefficient: { hardMin: 0.0, hardMax: 1.0 }
  visibleLightTransmittance: { hardMin: 0.0, hardMax: 1.0 }
  airInfiltration: { hardMin: 0.0, hardMax: 25.4, unit: "L/(s·m²)" }

outlierZThreshold: 3.5
outlierIqrFactor: 1.5
""",
                encoding="utf-8",
            )

            # 4. Dry-run must perform zero writes
            dry = self.cli_json(
                "ingest-map",
                "--silver", silver_dir,
                "--mapping", mapping_path,
                "--out-data", data_dir,
                "--quarantine", quarantine_dir,
                "--dry-run",
            )
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["gold_mapped_rows"], 5)
            self.assertEqual(dry["quarantined_rows"], 5)
            self.assertEqual(dry["deduplicated_rows"], 1)
            self.assertFalse((data_dir / "products").exists())
            self.assertFalse(quarantine_dir.exists())

            # 5. Execute ingest-map
            mapped = self.cli_json(
                "ingest-map",
                "--silver", silver_dir,
                "--mapping", mapping_path,
                "--out-data", data_dir,
                "--quarantine", quarantine_dir,
            )
            self.assertEqual(mapped["gold_mapped_rows"], 5)
            self.assertEqual(mapped["quarantined_rows"], 5)
            self.assertEqual(mapped["deduplicated_rows"], 1)
            self.assertEqual(
                mapped["by_reason"],
                {
                    "design-scope-mismatch": 1,
                    "missing-or-unparseable-core-metric": 1,
                    "bounds-hard-violation": 1,
                    "duplicate-id-conflict": 2,
                },
            )

            gold_csv = Path(mapped["gold_csv_path"])
            self.assertTrue(Path(mapped["gold_yaml_path"]).is_file())
            self.assertTrue(gold_csv.is_file())
            with gold_csv.open("r", encoding="utf-8", newline="") as handle:
                emitted_rows = list(csv.DictReader(handle))
            self.assertEqual(len(emitted_rows), 5)
            for erow in emitted_rows:
                self.assertNotIn("-", erow.values())
                self.assertTrue(erow["air_conditions"].strip())
                self.assertFalse(erow["air_infiltration"].startswith(("≤", "<=")))

            # 6. Gold gates: validate, build, audit, facts
            val = self.cli_json("--data", data_dir, "validate")
            self.assertTrue(val["valid"])
            self.cli_json("--data", data_dir, "--assets", assets_dir, "--db", db_path, "build")
            aud = self.cli_json("--data", data_dir, "--assets", assets_dir, "--db", db_path, "audit")
            self.assertTrue(aud["ok"], aud)

            facts_sentinel = self.cli_json(
                "--data", data_dir, "--assets", assets_dir, "--db", db_path,
                "facts", "product.testco.alpha.cpd-003",
            )
            shgc_stmt = next(s for s in facts_sentinel["statements"] if s["property"] == "solarHeatGainCoefficient")
            self.assertEqual(shgc_stmt["state"], "unknown")

            facts_ineq = self.cli_json(
                "--data", data_dir, "--assets", assets_dir, "--db", db_path,
                "facts", "product.testco.alpha.cpd-002",
            )
            air_stmt = next(s for s in facts_ineq["statements"] if s["property"] == "airInfiltration")
            self.assertEqual(air_stmt["quantity"]["value"], 0.3)
            self.assertIn("≤ 0.3", air_stmt["conditions"])
            self.assertEqual(air_stmt["siQuantity"]["unit"], "L/(s·m²)")

            # 7. Verify via ingest-verify (3-hop spot check, soft bound + peer outlier flags)
            ver = self.cli_json(
                "ingest-verify",
                "--silver", silver_dir,
                "--mapping", mapping_path,
                "--data", data_dir,
                "--assets", assets_dir,
                "--quarantine", quarantine_dir,
                "--out", out_prefix,
                "--spot-check", "5",
            )
            self.assertTrue(ver["passed"], ver)
            self.assertTrue(ver["row_accounting"]["bronze_equals_silver"])
            self.assertTrue(ver["row_accounting"]["silver_conserved"])
            self.assertEqual(ver["column_accounting"]["coverage_pct"], 100.0)
            self.assertEqual(ver["column_accounting"]["unaccounted"], [])
            self.assertEqual(ver["bounds_and_outliers"]["sentinel_counts"]["solarHeatGainCoefficient"], 1)
            self.assertEqual(ver["bounds_and_outliers"]["inequality_counts"]["airInfiltration"], 1)
            self.assertTrue(
                any(
                    v["variant_id"] == "product.testco.alpha.cpd-004" and v["severity"] == "warning"
                    for v in ver["bounds_and_outliers"]["bounds_violations"]
                )
            )
            self.assertTrue(
                any(
                    o["variant_id"] == "product.testco.alpha.cpd-004"
                    for o in ver["bounds_and_outliers"]["peer_outliers"]
                )
            )
            self.assertTrue(ver["spot_checks"]["passed"])
            self.assertEqual(ver["spot_checks"]["sampled_count"], 5)
            self.assertTrue(Path(f"{out_prefix}-report.json").is_file())
            self.assertTrue(Path(f"{out_prefix}-report.md").is_file())

            # 8. Negative verification: unaccounted Silver column fails exit code 1
            bad_manifest = dict(manifest)
            bad_manifest["columns"] = [*cols, "Extra Column"]
            (silver_dir / "manifest.json").write_text(json.dumps(bad_manifest, indent=2), encoding="utf-8")
            bad_ver = run_cli(
                "ingest-verify",
                "--silver", silver_dir,
                "--mapping", mapping_path,
                "--data", data_dir,
                "--assets", assets_dir,
                "--quarantine", quarantine_dir,
                "--out", out_prefix,
            )
            self.assertNotEqual(bad_ver.returncode, 0)
            bad_report = json.loads(bad_ver.stdout)
            self.assertFalse(bad_report["passed"])
            self.assertEqual(bad_report["column_accounting"]["unaccounted"], ["Extra Column"])

            # Negative verification: tampered Gold CSV value fails 3-hop spot check
            (silver_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            csv_text = gold_csv.read_text(encoding="utf-8")
            gold_csv.write_text(csv_text.replace("0.18", "0.95", 1), encoding="utf-8")
            tamper_ver = run_cli(
                "ingest-verify",
                "--silver", silver_dir,
                "--mapping", mapping_path,
                "--data", data_dir,
                "--assets", assets_dir,
                "--quarantine", quarantine_dir,
                "--out", out_prefix,
                "--spot-check", "5",
            )
            self.assertNotEqual(tamper_ver.returncode, 0)
            tamper_report = json.loads(tamper_ver.stdout)
            self.assertFalse(tamper_report["passed"])
            self.assertFalse(tamper_report["spot_checks"]["passed"])

            # 9. EPD quantityBasis + multi-scope + valueType:boolean + quarantine integrity
            epd_root = t / "epd_case"
            epd_data = epd_root / "data"
            epd_assets = epd_root / "assets"
            epd_db = epd_root / "epd.db"
            epd_silver = epd_root / "silver"
            epd_quarantine = epd_root / "quarantine"
            epd_out = epd_root / "reports" / "epd-batch"

            epd_rows = [
                ("EPD-001", "120.5", "15.2", "C1-C4", "true"),
                ("EPD-002", "110.0", "12.0", "C1-C4", "0"),
                ("EPD-BAD", "105.0", "10.0", "cradle-to-gate", "true"),
                ("EPD-BADBOOL", "100.0", "10.0", "C1-C4", "maybe"),
            ]
            epd_tr = "\n".join(
                f"<tr>{''.join(f'<td>{cell}</td>' for cell in row)}</tr>"
                for row in epd_rows
            )
            epd_html = epd_root / "epd.html"
            epd_root.mkdir(parents=True, exist_ok=True)
            epd_html.write_text(
                f"<html><body><table id='epdTable'>{epd_tr}</table></body></html>",
                encoding="utf-8",
            )
            epd_imp = self.cli_json(
                "--data", epd_data, "--assets", epd_assets,
                "import-source", epd_html, "--id", "testepd.batch-1",
                "--url", "https://example.com/epd.html", "--issuer", "Test EPD",
            )
            epd_src_id = epd_imp["source"]["id"]
            epd_src_sha = epd_imp["source"]["source"]["sha256"]
            epd_blob = Path(epd_imp["savedPath"])

            (epd_data / "guides.yaml").write_text(
                """propertyGuides:
  gwp: { title: GWP, summary: Global warming potential, ucumUnit: kg CO2e/m2 }
  verifiedFlag: { title: Verified Flag, summary: Third-party verified }
parameterGuides:
  frameType: { title: Frame, shape: enum, role: performance, summary: Frame type }
interfaceGuides:
  rough-opening: { title: Rough Opening, summary: Frame opening }
""",
                encoding="utf-8",
            )
            (epd_data / "ontology.yaml").write_text(
                f"""defaults:
  basis: manufacturer-declared
  evidence:
    - source: {epd_src_id}
      locator: {{ table: epdTable, section: Header }}
entities:
  - id: actor.epdco
    kind: actor
    label: EPDCo Manufacturing
  - id: envelope.openings.window
    kind: referenceDesign
    label: Reference Window
    expectedProfile:
      properties: [gwp, verifiedFlag]
      parameters: [frameType]
      interfaces: [rough-opening]
      materialRoles: [frame]
""",
                encoding="utf-8",
            )

            epd_silver.mkdir(parents=True, exist_ok=True)
            epd_manifest = {
                "batch_id": "epd-batch-1",
                "created_at": "2026-12-01T18:30:00Z",
                "adapter": "tests/epd_adapter",
                "sources": [
                    {
                        "source_id": epd_src_id,
                        "origin": "https://example.com/epd.html",
                        "media_type": "text/html",
                        "sha256": epd_src_sha,
                        "asset_path": str(epd_blob),
                        "row_count": len(epd_rows),
                    }
                ],
                "columns": ["EPD ID", "GWP A1-A3", "GWP C1-C4", "Scope C", "Verified"],
                "units": {"GWP A1-A3": "kg CO2e/m²", "GWP C1-C4": "kg CO2e/m²"},
                "footnotes": [],
                "denominator": {"registry": "Test EPD", "total_certified_skus_in_scope": 4},
            }
            (epd_silver / "manifest.json").write_text(json.dumps(epd_manifest, indent=2), encoding="utf-8")
            with (epd_silver / "records.jsonl").open("w", encoding="utf-8") as handle:
                for rnum, (eid, ga, gc, sc_c, ver_val) in enumerate(epd_rows, start=1):
                    handle.write(
                        json.dumps(
                            {
                                "source_id": epd_src_id,
                                "source_sha256": epd_src_sha,
                                "source_row": rnum,
                                "raw": {
                                    "EPD ID": eid,
                                    "GWP A1-A3": ga,
                                    "GWP C1-C4": gc,
                                    "Scope C": sc_c,
                                    "Verified": ver_val,
                                },
                                "context": {},
                                "footnotes": [],
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )

            epd_mapping = epd_root / "epd-mapping.yaml"
            epd_mapping.write_text(
                """schemaVersion: 1
specId: test-epd-v1
targetDesign: envelope.openings.window

productModel:
  id: product.epdco.panel
  label: EPDCo Panel
  manufacturedBy: actor.epdco
  variantIdTemplate: "product.epdco.panel.{sku_slug}"
  variantLabelTemplate: "EPDCo Panel ({epd_id})"
  csvFile: panel-skus.csv
  identifiers:
    - namespace: epd
      value: "{epd_id}"
  variantDefaults:
    defaults:
      basis: manufacturer-declared
      scope: A1-A3
      method: EN 15804
    links:
      - predicate: realizesDesign
        target: envelope.openings.window

derivedColumns:
  sku_slug:
    from: "EPD ID"
    transforms: [strip, slugify]
  gwp_c_scope:
    from: "Scope C"
    transforms: [strip]

sourceRef:
  sourceIdColumn: source_id
  locatorTemplate:
    table: epdTable
    row: "{epd_id}"

columns:
  "EPD ID":
    disposition: mapped
    target: identifier
    namespace: epd
    csvColumn: epd_id
    transforms: [strip]
  "GWP A1-A3":
    disposition: mapped
    target: property
    property: gwp
    csvColumn: gwp_a
    unit: "kg CO2e/m²"
    quantityBasis: "1 m² assembly"
    basis: manufacturer-declared
    method: EN 15804
    transforms: [strip, parse_float]
  "GWP C1-C4":
    disposition: mapped
    target: property
    property: gwp
    csvColumn: gwp_c
    unit: "kg CO2e/m²"
    scope: "{gwp_c_scope}"
    quantityBasis: "1 m² assembly"
    basis: manufacturer-declared
    method: EN 15804
    transforms: [strip, parse_float]
  "Scope C":
    disposition: unmapped_residual
    reason: "Module scope column consumed via derivedColumns."
  "Verified":
    disposition: mapped
    target: property
    property: verifiedFlag
    valueType: boolean
    csvColumn: verified
    scope: whole-window
    basis: manufacturer-declared
    method: EN 15804
    transforms: [strip]

quarantineRules:
  requiredMetrics: ["GWP A1-A3", "GWP C1-C4"]

bounds:
  gwp: { hardMin: 0.0, hardMax: 5000.0 }
""",
                encoding="utf-8",
            )

            epd_mapped = self.cli_json(
                "ingest-map",
                "--silver", epd_silver,
                "--mapping", epd_mapping,
                "--out-data", epd_data,
                "--quarantine", epd_quarantine,
            )
            self.assertEqual(epd_mapped["gold_mapped_rows"], 2)
            self.assertEqual(epd_mapped["quarantined_rows"], 2)
            self.assertEqual(
                epd_mapped["by_reason"],
                {"standard-or-scope-conflict": 1, "missing-or-unparseable-core-metric": 1},
            )

            epd_val = self.cli_json("--data", epd_data, "validate")
            self.assertTrue(epd_val["valid"])
            self.cli_json("--data", epd_data, "--assets", epd_assets, "--db", epd_db, "build")
            epd_facts = self.cli_json(
                "--data", epd_data, "--assets", epd_assets, "--db", epd_db,
                "facts", "product.epdco.panel.epd-001",
            )
            gwp_by_scope = {s["scope"]: s for s in epd_facts["statements"] if s["property"] == "gwp"}
            self.assertEqual(set(gwp_by_scope.keys()), {"A1-A3", "C1-C4"})
            self.assertEqual(gwp_by_scope["A1-A3"]["quantity"]["value"], 120.5)
            self.assertEqual(gwp_by_scope["A1-A3"]["quantity"]["basis"], "1 m² assembly")
            self.assertEqual(gwp_by_scope["C1-C4"]["quantity"]["value"], 15.2)
            self.assertEqual(gwp_by_scope["C1-C4"]["quantity"]["basis"], "1 m² assembly")
            ver_stmt_1 = next(s for s in epd_facts["statements"] if s["property"] == "verifiedFlag")
            self.assertIs(ver_stmt_1["value"], True)
            epd_facts_2 = self.cli_json(
                "--data", epd_data, "--assets", epd_assets, "--db", epd_db,
                "facts", "product.epdco.panel.epd-002",
            )
            ver_stmt_2 = next(s for s in epd_facts_2["statements"] if s["property"] == "verifiedFlag")
            self.assertIs(ver_stmt_2["value"], False)

            epd_ver = self.cli_json(
                "ingest-verify",
                "--silver", epd_silver,
                "--mapping", epd_mapping,
                "--data", epd_data,
                "--assets", epd_assets,
                "--quarantine", epd_quarantine,
                "--out", epd_out,
                "--spot-check", "2",
            )
            self.assertTrue(epd_ver["passed"], epd_ver)
            self.assertTrue(epd_ver["spot_checks"]["passed"], epd_ver["spot_checks"])
            self.assertEqual(epd_ver["spot_checks"]["sampled_count"], 2)

            # Negative verification: duplicate quarantine row, invalid reason_code, & fabricated key fail row_accounting
            q_file = epd_quarantine / "quarantine.jsonl"
            orig_q = q_file.read_text(encoding="utf-8")
            q_lines = [ln for ln in orig_q.splitlines() if ln.strip()]
            q_file.write_text(orig_q + q_lines[0] + "\n", encoding="utf-8")
            dup_q_ver = run_cli(
                "ingest-verify",
                "--silver", epd_silver,
                "--mapping", epd_mapping,
                "--data", epd_data,
                "--assets", epd_assets,
                "--quarantine", epd_quarantine,
                "--out", epd_out,
            )
            self.assertNotEqual(dup_q_ver.returncode, 0)
            dup_q_report = json.loads(dup_q_ver.stdout)
            self.assertFalse(dup_q_report["passed"])
            self.assertFalse(dup_q_report["row_accounting"]["silver_conserved"])
            self.assertFalse(dup_q_report["row_accounting"]["quarantine_unique_rows"])

            bad_q_entry = json.loads(q_lines[0])
            bad_q_entry["reason_code"] = "bogus-reason"
            q_file.write_text("\n".join([json.dumps(bad_q_entry), *q_lines[1:]]) + "\n", encoding="utf-8")
            bad_rc_ver = run_cli(
                "ingest-verify",
                "--silver", epd_silver,
                "--mapping", epd_mapping,
                "--data", epd_data,
                "--assets", epd_assets,
                "--quarantine", epd_quarantine,
                "--out", epd_out,
            )
            self.assertNotEqual(bad_rc_ver.returncode, 0)
            bad_rc_report = json.loads(bad_rc_ver.stdout)
            self.assertFalse(bad_rc_report["passed"])
            self.assertFalse(bad_rc_report["row_accounting"]["silver_conserved"])
            self.assertFalse(bad_rc_report["row_accounting"]["quarantine_valid_reasons"])

            fab_q_entry = json.loads(q_lines[0])
            fab_q_entry["source_row"] = 999
            q_file.write_text("\n".join([json.dumps(fab_q_entry), *q_lines[1:]]) + "\n", encoding="utf-8")
            fab_ver = run_cli(
                "ingest-verify",
                "--silver", epd_silver,
                "--mapping", epd_mapping,
                "--data", epd_data,
                "--assets", epd_assets,
                "--quarantine", epd_quarantine,
                "--out", epd_out,
            )
            self.assertNotEqual(fab_ver.returncode, 0)
            fab_report = json.loads(fab_ver.stdout)
            self.assertFalse(fab_report["passed"])
            self.assertFalse(fab_report["row_accounting"]["silver_conserved"])
            self.assertFalse(fab_report["row_accounting"]["quarantine_in_silver"])


if __name__ == "__main__":
    unittest.main()
