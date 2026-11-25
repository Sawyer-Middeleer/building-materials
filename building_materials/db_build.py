"""Atomic SQLite v2 build and staleness guard."""

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

from .compiler import compile_dir, compute_data_fingerprint
from .model import CompiledBundle, ROOT
from .validator import validate_bundle


def build_db(bundle: CompiledBundle, db_path: Path) -> dict:
    """Materialize a validated CompiledBundle atomically into a SQLite v2 database."""
    target = Path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = (ROOT / "schema.sql").read_text(encoding="utf-8")

    with NamedTemporaryFile(dir=target.parent, suffix=".tmp.db", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    conn = sqlite3.connect(tmp_path)
    try:
        conn.executescript(schema_sql)
        citation_count = 0
        guide_nodes = bundle.guide.get("nodes") or {}
        guide_props = bundle.guide.get("properties") or {}
        guide_params = bundle.guide.get("parameters") or {}
        guide_ifaces = bundle.guide.get("interfaces") or {}

        with conn:
            for node in bundle.nodes:
                nid = node["id"]
                prov = bundle.provenance.get(nid)
                conn.execute(
                    """INSERT INTO nodes (
                           id, kind, label, description, revision, scale, stage,
                           parameters_json, expected_profile_json, source_file
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        nid,
                        node["kind"],
                        node["label"],
                        node.get("description"),
                        node.get("revision"),
                        node.get("scale"),
                        node.get("stage"),
                        json.dumps(node["parameters"]) if "parameters" in node else None,
                        json.dumps(node["expectedProfile"]) if "expectedProfile" in node else None,
                        prov.file if prov else None,
                    ),
                )
                if src := node.get("source"):
                    conn.execute(
                        """INSERT INTO sources (
                               node_id, origin, media_type, issuer, issued_on,
                               retrieved_at, retrieved_on, valid_until, sha256
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            nid,
                            src["origin"],
                            src["mediaType"],
                            src.get("issuer"),
                            src.get("issuedOn"),
                            src.get("retrievedAt"),
                            src.get("retrievedOn"),
                            src.get("validUntil"),
                            src.get("sha256"),
                        ),
                    )
                ident_tokens = []
                for ident in node.get("identifiers", ()):
                    conn.execute(
                        "INSERT INTO node_identifiers (node_id, namespace, value) VALUES (?, ?, ?)",
                        (nid, ident["namespace"], ident["value"]),
                    )
                    ident_tokens.append(f"{ident['namespace']} {ident['value']}")

                g_summary = ""
                if g := guide_nodes.get(nid):
                    g_summary = g["summary"]
                    conn.execute(
                        """INSERT INTO node_guides (
                               node_id, summary, how_it_works, why_it_matters,
                               tradeoffs, steps_json, chemistry_json, firm_json
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            nid,
                            g["summary"],
                            g.get("howItWorks"),
                            g.get("whyItMatters"),
                            g.get("tradeoffs"),
                            json.dumps(g["steps"]) if "steps" in g else None,
                            json.dumps(g["chemistry"]) if "chemistry" in g else None,
                            json.dumps(g["firm"]) if "firm" in g else None,
                        ),
                    )

                conn.execute(
                    "INSERT INTO nodes_fts (node_id, label, description, identifiers, guide_summary) VALUES (?, ?, ?, ?, ?)",
                    (
                        nid,
                        node["label"],
                        node.get("description") or "",
                        " ".join(ident_tokens),
                        g_summary,
                    ),
                )

            for prop_key, pg in guide_props.items():
                conn.execute(
                    """INSERT INTO property_guides (
                           property, title, summary, better_direction,
                           typical_range, why_it_matters, ucum_unit, external_refs_json, bands_json
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        prop_key,
                        pg["title"],
                        pg["summary"],
                        pg.get("betterDirection"),
                        pg.get("typicalRange"),
                        pg.get("whyItMatters"),
                        pg.get("ucumUnit"),
                        json.dumps(pg["externalRefs"]) if "externalRefs" in pg else None,
                        json.dumps(pg["bands"]) if "bands" in pg else None,
                    ),
                )

            for param_key, pmg in guide_params.items():
                conn.execute(
                    """INSERT INTO parameter_guides (parameter, title, shape, role, unit, summary)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        param_key,
                        pmg.get("title"),
                        pmg["shape"],
                        pmg["role"],
                        pmg.get("unit"),
                        pmg["summary"],
                    ),
                )

            for iface_key, ig in guide_ifaces.items():
                conn.execute(
                    """INSERT INTO interface_guides (interface, title, summary, typical_mates_json)
                       VALUES (?, ?, ?, ?)""",
                    (
                        iface_key,
                        ig.get("title"),
                        ig["summary"],
                        json.dumps(ig["typicalMates"]) if "typicalMates" in ig else None,
                    ),
                )

            for stmt in bundle.statements:
                sid = stmt["id"]
                prov = bundle.provenance.get(sid)
                qty = stmt.get("quantity") or {}
                si = stmt.get("siQuantity") or {}
                qual = stmt.get("qualifiers") or {}
                q_qty = qual.get("quantity") or {}

                val = stmt.get("value")
                if val is None:
                    val_text, val_type = None, None
                elif isinstance(val, bool):
                    val_text, val_type = ("true" if val else "false"), "boolean"
                else:
                    val_text, val_type = str(val), "string"

                conn.execute(
                    """INSERT INTO statements (
                           id, subject_id, predicate, target_id, property,
                           value_text, value_type,
                           quantity_value, quantity_min, quantity_max, quantity_unit, quantity_basis,
                           si_value, si_min, si_max, si_unit,
                           state, scope, method, conditions,
                           geography, pcr, valid_until, plant_actor_id,
                           basis, qual_role, qual_position, qual_interface, qual_sequence,
                           qual_qty_value, qual_qty_min, qual_qty_max, qual_qty_unit, qual_qty_basis,
                           inherited_from, source_file
                       ) VALUES (
                           ?, ?, ?, ?, ?,
                           ?, ?,
                           ?, ?, ?, ?, ?,
                           ?, ?, ?, ?,
                           ?, ?, ?, ?,
                           ?, ?, ?, ?,
                           ?, ?, ?, ?, ?,
                           ?, ?, ?, ?, ?,
                           ?, ?
                       )""",
                    (
                        sid,
                        stmt["subject"],
                        stmt.get("predicate"),
                        stmt.get("target"),
                        stmt.get("property"),
                        val_text,
                        val_type,
                        qty.get("value"),
                        qty.get("min"),
                        qty.get("max"),
                        qty.get("unit"),
                        qty.get("basis"),
                        si.get("value"),
                        si.get("min"),
                        si.get("max"),
                        si.get("unit"),
                        stmt.get("state"),
                        stmt.get("scope"),
                        stmt.get("method"),
                        stmt.get("conditions"),
                        stmt.get("geography"),
                        stmt.get("pcr"),
                        stmt.get("validUntil"),
                        stmt.get("plantActor"),
                        stmt["basis"],
                        qual.get("role"),
                        qual.get("position"),
                        qual.get("interface"),
                        qual.get("sequence"),
                        q_qty.get("value"),
                        q_qty.get("min"),
                        q_qty.get("max"),
                        q_qty.get("unit"),
                        q_qty.get("basis"),
                        stmt.get("inheritedFrom"),
                        prov.file if prov else None,
                    ),
                )
                for ev in stmt["evidence"]:
                    loc = ev["locator"]
                    conn.execute(
                        """INSERT INTO citations (
                               statement_id, source_id, page, section, table_name,
                               row_name, column_name, figure, anchor, quote
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            sid,
                            ev["source"],
                            loc.get("page"),
                            loc.get("section"),
                            loc.get("table"),
                            loc.get("row"),
                            loc.get("column"),
                            loc.get("figure"),
                            loc.get("anchor"),
                            loc.get("quote"),
                        ),
                    )
                    citation_count += 1

            for stmt in bundle.statements:
                for dep in stmt.get("derivedFrom", ()):
                    conn.execute(
                        "INSERT INTO statement_derivations (statement_id, derived_from) VALUES (?, ?)",
                        (stmt["id"], dep),
                    )

            built_at = datetime.now(UTC).isoformat()
            meta_rows = [
                ("schema_version", "2"),
                ("data_fingerprint", bundle.fingerprint),
                ("built_at", built_at),
                ("node_count", str(len(bundle.nodes))),
                ("statement_count", str(len(bundle.statements))),
                ("citation_count", str(citation_count)),
                ("guide_node_count", str(len(guide_nodes))),
                ("guide_property_count", str(len(guide_props))),
            ]
            conn.executemany("INSERT INTO build_meta (key, value) VALUES (?, ?)", meta_rows)
    except BaseException:
        conn.close()
        tmp_path.unlink(missing_ok=True)
        raise
    conn.close()

    os.replace(tmp_path, target)
    return {
        "db": str(target.resolve()),
        "schemaVersion": 2,
        "fingerprint": bundle.fingerprint,
        "builtAt": built_at,
        "nodes": len(bundle.nodes),
        "statements": len(bundle.statements),
        "citations": citation_count,
        "guideNodes": len(guide_nodes),
        "guideProperties": len(guide_props),
    }


def _read_db_fingerprint(db_path: Path) -> str | None:
    if not db_path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT value FROM build_meta WHERE key = 'data_fingerprint'"
            ).fetchone()
            return row[0] if row else None
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def ensure_db(
    data_dir: Path,
    db_path: Path,
    *,
    force: bool = False,
    auto_rebuild: bool = True,
) -> Path:
    """Return a fresh SQLite DB path, atomically rebuilding if missing or stale."""
    if not auto_rebuild:
        if not db_path.is_file():
            raise FileNotFoundError(f"Database not found (and --no-rebuild is set): {db_path}")
        return db_path

    current_fp = compute_data_fingerprint(data_dir)
    if not force and _read_db_fingerprint(db_path) == current_fp:
        return db_path

    bundle = validate_bundle(compile_dir(data_dir))
    build_db(bundle, db_path)
    return db_path
