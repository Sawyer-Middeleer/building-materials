"""SQLite v2 primary runtime store: read hydration, FTS5 search, walks, explain, and citations."""

from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit, urlunsplit

from .compare import catalog_stats, classify_band, compare_nodes
from .db_build import build_db, ensure_db  # noqa: F401 - re-exported for CLI/callers
from .gaps import find_gaps
from .model import COMPOSITION, TRACE_FORWARD, TRACE_REVERSE, USED_BY
from .sources import asset_path

FTS_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
SQL_IN_BATCH_SIZE = 500


def _iter_chunks(items: list, size: int = SQL_IN_BATCH_SIZE):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _sanitize_fts_query(raw: str) -> str | None:
    tokens = FTS_TOKEN_RE.findall(raw or "")
    if not tokens:
        return None
    return " AND ".join(f'"{tok}"*' for tok in tokens)


class MaterialStore:
    """Read-only SQLite v2 query engine for the building materials graph."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path).resolve()
        self.conn = sqlite3.connect(
            f"file:{self.db_path.as_posix()}?mode=ro",
            uri=True,
        )
        self.conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "MaterialStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def meta(self) -> dict:
        rows = self.conn.execute("SELECT key, value FROM build_meta").fetchall()
        data = {r["key"]: r["value"] for r in rows}
        return {
            "schemaVersion": int(data.get("schema_version", "2")),
            "fingerprint": data.get("data_fingerprint", ""),
            "builtAt": data.get("built_at", ""),
            "counts": {
                "nodes": int(data.get("node_count", "0")),
                "statements": int(data.get("statement_count", "0")),
                "citations": int(data.get("citation_count", "0")),
                "guideNodes": int(data.get("guide_node_count", "0")),
                "guideProperties": int(data.get("guide_property_count", "0")),
            },
        }

    def _hydrate_nodes(self, rows: list[sqlite3.Row], *, include_guide: bool = False) -> list[dict]:
        if not rows:
            return []
        ids = list(dict.fromkeys(r["id"] for r in rows))

        sources_map: dict[str, dict] = {}
        idents_map: dict[str, list[dict]] = defaultdict(list)
        guides_map: dict[str, dict] = {}

        for chunk in _iter_chunks(ids):
            ph = ",".join("?" * len(chunk))
            for sr in self.conn.execute(f"SELECT * FROM sources WHERE node_id IN ({ph})", chunk):
                src: dict = {"origin": sr["origin"], "mediaType": sr["media_type"]}
                for col, key in (
                    ("issuer", "issuer"),
                    ("issued_on", "issuedOn"),
                    ("retrieved_at", "retrievedAt"),
                    ("retrieved_on", "retrievedOn"),
                    ("valid_until", "validUntil"),
                    ("sha256", "sha256"),
                ):
                    if sr[col] is not None:
                        src[key] = sr[col]
                sources_map[sr["node_id"]] = src

            for ir in self.conn.execute(
                f"SELECT node_id, namespace, value FROM node_identifiers WHERE node_id IN ({ph}) ORDER BY namespace, value",
                chunk,
            ):
                idents_map[ir["node_id"]].append({"namespace": ir["namespace"], "value": ir["value"]})

            if include_guide:
                for gr in self.conn.execute(f"SELECT * FROM node_guides WHERE node_id IN ({ph})", chunk):
                    guides_map[gr["node_id"]] = self._row_to_node_guide(gr)

        result = []
        for r in rows:
            nid = r["id"]
            node: dict = {"id": nid, "kind": r["kind"], "label": r["label"]}
            for col in ("description", "revision", "scale", "stage"):
                if r[col] is not None:
                    node[col] = r[col]
            if r["parameters_json"] is not None:
                node["parameters"] = json.loads(r["parameters_json"])
            if r["expected_profile_json"] is not None:
                node["expectedProfile"] = json.loads(r["expected_profile_json"])
            if nid in idents_map:
                node["identifiers"] = idents_map[nid]
            if nid in sources_map:
                node["source"] = sources_map[nid]
            if include_guide and nid in guides_map:
                node["guide"] = guides_map[nid]
            result.append(node)
        return result

    def _row_to_node_guide(self, gr: sqlite3.Row) -> dict:
        g: dict = {"summary": gr["summary"]}
        for col, key in (
            ("how_it_works", "howItWorks"),
            ("why_it_matters", "whyItMatters"),
            ("tradeoffs", "tradeoffs"),
        ):
            if gr[col] is not None:
                g[key] = gr[col]
        for col, key in (
            ("steps_json", "steps"),
            ("chemistry_json", "chemistry"),
            ("firm_json", "firm"),
        ):
            if gr[col] is not None:
                g[key] = json.loads(gr[col])
        return g

    def _row_to_property_guide(self, pr: sqlite3.Row) -> dict:
        g: dict = {"title": pr["title"], "summary": pr["summary"]}
        for col, key in (
            ("better_direction", "betterDirection"),
            ("typical_range", "typicalRange"),
            ("why_it_matters", "whyItMatters"),
            ("ucum_unit", "ucumUnit"),
        ):
            if pr[col] is not None:
                g[key] = pr[col]
        if pr["external_refs_json"] is not None:
            g["externalRefs"] = json.loads(pr["external_refs_json"])
        if pr["bands_json"] is not None:
            g["bands"] = json.loads(pr["bands_json"])
        return g

    def _hydrate_statements(self, rows: list[sqlite3.Row]) -> list[dict]:
        if not rows:
            return []
        ids = list(dict.fromkeys(r["id"] for r in rows))

        cites_map: dict[str, list[dict]] = defaultdict(list)
        derivs_map: dict[str, list[str]] = defaultdict(list)

        for chunk in _iter_chunks(ids):
            ph = ",".join("?" * len(chunk))
            for cr in self.conn.execute(f"SELECT * FROM citations WHERE statement_id IN ({ph})", chunk):
                loc: dict = {}
                for col, key in (
                    ("page", "page"),
                    ("section", "section"),
                    ("table_name", "table"),
                    ("row_name", "row"),
                    ("column_name", "column"),
                    ("figure", "figure"),
                    ("anchor", "anchor"),
                    ("quote", "quote"),
                ):
                    if cr[col] is not None:
                        loc[key] = cr[col]
                cites_map[cr["statement_id"]].append({"source": cr["source_id"], "locator": loc})

            for dr in self.conn.execute(
                f"SELECT statement_id, derived_from FROM statement_derivations WHERE statement_id IN ({ph})",
                chunk,
            ):
                derivs_map[dr["statement_id"]].append(dr["derived_from"])

        result = []
        for r in rows:
            sid = r["id"]
            stmt: dict = {"id": sid, "subject": r["subject_id"], "basis": r["basis"]}
            if r["predicate"] is not None:
                stmt["predicate"] = r["predicate"]
                stmt["target"] = r["target_id"]
            else:
                stmt["property"] = r["property"]
                if r["value_text"] is not None:
                    stmt["value"] = (r["value_text"] == "true") if r["value_type"] == "boolean" else r["value_text"]
                elif r["quantity_unit"] is not None:
                    qty: dict = {"unit": r["quantity_unit"]}
                    if r["quantity_value"] is not None:
                        qty["value"] = r["quantity_value"]
                    else:
                        qty["min"] = r["quantity_min"]
                        qty["max"] = r["quantity_max"]
                    if r["quantity_basis"] is not None:
                        qty["basis"] = r["quantity_basis"]
                    stmt["quantity"] = qty
                elif r["state"] is not None:
                    stmt["state"] = r["state"]

            if r["si_unit"] is not None:
                si: dict = {"unit": r["si_unit"]}
                if r["si_value"] is not None:
                    si["value"] = r["si_value"]
                else:
                    si["min"] = r["si_min"]
                    si["max"] = r["si_max"]
                stmt["siQuantity"] = si

            for col, key in (
                ("scope", "scope"),
                ("method", "method"),
                ("conditions", "conditions"),
                ("geography", "geography"),
                ("pcr", "pcr"),
                ("valid_until", "validUntil"),
                ("plant_actor_id", "plantActor"),
                ("inherited_from", "inheritedFrom"),
            ):
                if r[col] is not None:
                    stmt[key] = r[col]

            qual: dict = {}
            if r["qual_role"] is not None:
                qual["role"] = r["qual_role"]
            if r["qual_position"] is not None:
                qual["position"] = r["qual_position"]
            if r["qual_interface"] is not None:
                qual["interface"] = r["qual_interface"]
            if r["qual_sequence"] is not None:
                qual["sequence"] = r["qual_sequence"]
            if r["qual_qty_unit"] is not None:
                q_qty: dict = {"unit": r["qual_qty_unit"]}
                if r["qual_qty_value"] is not None:
                    q_qty["value"] = r["qual_qty_value"]
                else:
                    q_qty["min"] = r["qual_qty_min"]
                    q_qty["max"] = r["qual_qty_max"]
                if r["qual_qty_basis"] is not None:
                    q_qty["basis"] = r["qual_qty_basis"]
                qual["quantity"] = q_qty
            if qual:
                stmt["qualifiers"] = qual

            stmt["evidence"] = cites_map.get(sid, [])
            if sid in derivs_map:
                stmt["derivedFrom"] = derivs_map[sid]
            result.append(stmt)
        return result

    def get_node(self, node_id: str, *, include_guide: bool = True) -> dict:
        row = self.conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
        if row is None:
            raise ValueError(f"Unknown node ID: {node_id}")
        return self._hydrate_nodes([row], include_guide=include_guide)[0]

    def list_nodes(
        self,
        *,
        kind: str | None = None,
        prefix: str | None = None,
        namespace: str | None = None,
        identifier: str | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = []
        params: list = []
        joins = []

        if kind:
            clauses.append("n.kind = ?")
            params.append(kind)
        if prefix:
            clauses.append("(n.id = ? OR n.id LIKE ?)")
            params.extend([prefix, f"{prefix}.%"])
        if namespace or identifier:
            joins.append("JOIN node_identifiers ni ON ni.node_id = n.id")
            if namespace:
                clauses.append("ni.namespace = ?")
                params.append(namespace)
            if identifier:
                clauses.append("ni.value = ?")
                params.append(identifier)
        if q:
            fts_q = _sanitize_fts_query(q)
            if fts_q is None:
                return {"items": [], "total": 0, "limit": limit, "offset": offset, "hasMore": False}
            joins.append("JOIN nodes_fts fts ON fts.node_id = n.id")
            clauses.append("nodes_fts MATCH ?")
            params.append(fts_q)

        join_sql = " ".join(joins)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        total = self.conn.execute(
            f"SELECT COUNT(DISTINCT n.id) FROM nodes n {join_sql} {where_sql}", params
        ).fetchone()[0]
        rows = self.conn.execute(
            f"SELECT DISTINCT n.* FROM nodes n {join_sql} {where_sql} ORDER BY n.id LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        items = self._hydrate_nodes(rows)
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "hasMore": offset + len(items) < total,
        }

    def search(self, query: str, *, kind: str | None = None, limit: int = 50, offset: int = 0) -> dict:
        fts_q = _sanitize_fts_query(query)
        if fts_q is None:
            return {"items": [], "total": 0, "limit": limit, "offset": offset, "hasMore": False}
        clauses = ["nodes_fts MATCH ?"]
        params: list = [fts_q]
        if kind:
            clauses.append("n.kind = ?")
            params.append(kind)
        where_sql = " AND ".join(clauses)
        total = self.conn.execute(
            f"SELECT COUNT(*) FROM nodes_fts fts JOIN nodes n ON n.id = fts.node_id WHERE {where_sql}",
            params,
        ).fetchone()[0]
        rows = self.conn.execute(
            f"""SELECT n.* FROM nodes_fts fts
                JOIN nodes n ON n.id = fts.node_id
                WHERE {where_sql}
                ORDER BY bm25(nodes_fts), n.id
                LIMIT ? OFFSET ?""",
            [*params, limit, offset],
        ).fetchall()
        items = self._hydrate_nodes(rows, include_guide=True)
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "hasMore": offset + len(items) < total,
        }

    def list_statements(
        self,
        *,
        subject: str | None = None,
        target: str | None = None,
        predicate: str | None = None,
        property: str | None = None,
        scope: str | None = None,
        basis: str | None = None,
        state: str | None = None,
        geography: str | None = None,
        active_on: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = []
        params: list = []
        for col, val in (
            ("subject_id", subject),
            ("target_id", target),
            ("predicate", predicate),
            ("property", property),
            ("scope", scope),
            ("basis", basis),
            ("state", state),
            ("geography", geography),
        ):
            if val is not None:
                clauses.append(f"{col} = ?")
                params.append(val)
        if active_on is not None:
            clauses.append("(valid_until IS NULL OR valid_until >= ?)")
            params.append(active_on)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        total = self.conn.execute(f"SELECT COUNT(*) FROM statements {where_sql}", params).fetchone()[0]
        rows = self.conn.execute(
            f"SELECT * FROM statements {where_sql} ORDER BY id LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        items = self._hydrate_statements(rows)
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "hasMore": offset + len(items) < total,
        }

    def facts(self, node_id: str, *, include_inherited: bool = True) -> dict:
        subject = self.get_node(node_id, include_guide=False)
        sql = "SELECT * FROM statements WHERE subject_id = ? AND property IS NOT NULL"
        if not include_inherited:
            sql += " AND inherited_from IS NULL"
        sql += " ORDER BY id"
        rows = self.conn.execute(sql, (node_id,)).fetchall()
        return {"subject": subject, "statements": self._hydrate_statements(rows)}

    def _all_nodes_by_id(self, ids: set[str]) -> list[dict]:
        if not ids:
            return []
        ordered = sorted(ids)
        rows: list[sqlite3.Row] = []
        for chunk in _iter_chunks(ordered):
            ph = ",".join("?" * len(chunk))
            rows.extend(
                self.conn.execute(f"SELECT * FROM nodes WHERE id IN ({ph}) ORDER BY id", chunk).fetchall()
            )
        rows.sort(key=lambda r: r["id"])
        return self._hydrate_nodes(rows)

    def _all_statements_by_id(self, ids: set[str]) -> list[dict]:
        if not ids:
            return []
        ordered = sorted(ids)
        rows: list[sqlite3.Row] = []
        for chunk in _iter_chunks(ordered):
            ph = ",".join("?" * len(chunk))
            rows.extend(
                self.conn.execute(f"SELECT * FROM statements WHERE id IN ({ph}) ORDER BY id", chunk).fetchall()
            )
        rows.sort(key=lambda r: r["id"])
        return self._hydrate_statements(rows)

    def walk(self, node_id: str, *, trace: bool) -> dict:
        self.get_node(node_id, include_guide=False)
        pending = deque([node_id])
        seen: set[str] = set()
        selected: set[str] = set()
        forward = TRACE_FORWARD if trace else COMPOSITION
        reverse = TRACE_REVERSE if trace else set()

        while pending:
            current = pending.popleft()
            if current in seen:
                continue
            seen.add(current)

            for r in self.conn.execute(
                "SELECT id, predicate, target_id, property FROM statements WHERE subject_id = ?",
                (current,),
            ):
                if r["predicate"] in forward:
                    selected.add(r["id"])
                    pending.append(r["target_id"])
                elif r["property"] is not None:
                    selected.add(r["id"])

            if trace:
                for r in self.conn.execute(
                    """SELECT s.id, s.predicate, s.subject_id, n.stage
                       FROM statements s JOIN nodes n ON n.id = s.subject_id
                       WHERE s.target_id = ?""",
                    (current,),
                ):
                    if r["predicate"] in reverse or (
                        r["predicate"] == "uses"
                        and current == node_id
                        and r["stage"] != "fabrication"
                    ):
                        selected.add(r["id"])
                        pending.append(r["subject_id"])

        stmts = self._all_statements_by_id(selected)
        seen.update(ev["source"] for s in stmts for ev in s["evidence"])
        return {"root": node_id, "nodes": self._all_nodes_by_id(seen), "statements": stmts}

    def used_by(self, node_id: str) -> dict:
        self.get_node(node_id, include_guide=False)
        pending = deque([node_id])
        seen: set[str] = set()
        selected: set[str] = set()
        while pending:
            current = pending.popleft()
            if current in seen:
                continue
            seen.add(current)
            for r in self.conn.execute(
                "SELECT id, subject_id, predicate FROM statements WHERE target_id = ?",
                (current,),
            ):
                if r["predicate"] in USED_BY:
                    selected.add(r["id"])
                    pending.append(r["subject_id"])
        stmts = self._all_statements_by_id(selected)
        seen.update(ev["source"] for s in stmts for ev in s["evidence"])
        return {"root": node_id, "nodes": self._all_nodes_by_id(seen), "statements": stmts}

    def classify_band(self, property_name: str, si_value: float | None) -> dict | None:
        return classify_band(self, property_name, si_value)

    def catalog_stats(self, design_id: str, property_name: str, scope: str | None = None) -> dict | None:
        return catalog_stats(self, design_id, property_name, scope)

    def compare(self, left_id: str, right_id: str, *, profile_id: str | None = None) -> dict:
        return compare_nodes(self, left_id, right_id, profile_id=profile_id)

    def explain(self, key: str) -> dict:
        nr = self.conn.execute("SELECT * FROM node_guides WHERE node_id = ?", (key,)).fetchone()
        if nr is not None:
            return {
                "kind": "node",
                "node": self.get_node(key, include_guide=False),
                "guide": self._row_to_node_guide(nr),
            }
        pr = self.conn.execute("SELECT * FROM property_guides WHERE property = ?", (key,)).fetchone()
        if pr is not None:
            return {
                "kind": "property",
                "property": key,
                "guide": self._row_to_property_guide(pr),
            }
        pmr = self.conn.execute("SELECT * FROM parameter_guides WHERE parameter = ?", (key,)).fetchone()
        if pmr is not None:
            g: dict = {"shape": pmr["shape"], "role": pmr["role"], "summary": pmr["summary"]}
            if pmr["title"] is not None:
                g["title"] = pmr["title"]
            if pmr["unit"] is not None:
                g["unit"] = pmr["unit"]
            return {"kind": "parameter", "parameter": key, "guide": g}
        ir = self.conn.execute("SELECT * FROM interface_guides WHERE interface = ?", (key,)).fetchone()
        if ir is not None:
            g = {"summary": ir["summary"]}
            if ir["title"] is not None:
                g["title"] = ir["title"]
            if ir["typical_mates_json"] is not None:
                g["typicalMates"] = json.loads(ir["typical_mates_json"])
            return {"kind": "interface", "interface": key, "guide": g}
        raise ValueError(f"No guide entry for: {key}")

    def cite(self, statement_id: str, assets: Path) -> dict:
        row = self.conn.execute("SELECT * FROM statements WHERE id = ?", (statement_id,)).fetchone()
        if row is None:
            raise ValueError(f"Unknown statement ID: {statement_id}")
        stmt = self._hydrate_statements([row])[0]
        evidence = []
        for citation in stmt["evidence"]:
            src = self.get_node(citation["source"], include_guide=False)
            meta = src["source"]
            origin = meta["origin"]
            digest = meta.get("sha256")
            snapshot = asset_path(assets, digest, meta["mediaType"]) if digest else None
            captured = snapshot is not None and snapshot.is_file()
            if captured and hashlib.sha256(snapshot.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Snapshot hash mismatch for {src['id']}")
            href = snapshot.resolve().as_uri() if captured else origin
            locator = citation["locator"]
            fragment = f"page={locator['page']}" if "page" in locator else locator.get("anchor")
            if fragment:
                href = urlunsplit(urlsplit(href)._replace(fragment=fragment))
            evidence.append({
                "source": src,
                "locator": locator,
                "href": href,
                "capture": "saved" if captured else "link-only",
                **({"savedPath": str(snapshot.resolve())} if captured else {}),
            })
        return {"statement": stmt, "evidence": evidence}

    def gaps(
        self,
        assets: Path,
        node_id: str | None = None,
        *,
        tier: str = "assembly",
        category: str | None = None,
    ) -> dict:
        return find_gaps(self, assets, node_id, tier=tier, category=category)
