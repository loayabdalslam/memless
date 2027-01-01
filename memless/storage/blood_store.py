from __future__ import annotations

import json
import math
import os
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memless.models import AgentContext, Branch, Edge, Node, NodeType, Visibility, utc_now


def _find_blood_binary() -> str | None:
    env_bin = os.environ.get("MEMLESS_BLOOD_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    pkg_dir = Path(__file__).resolve().parent.parent
    root = pkg_dir.parent
    for candidate in (
        pkg_dir / "bin" / "memless.exe",
        pkg_dir / "bin" / "memless",
        root / "blood" / "memless.exe",
        root / "blood" / "memless",
        root / "blood" / "engine.exe",
        root / "blood" / "engine",
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def _utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


def _tokenize_simple(text: str) -> set[str]:
    for ch in ".,?!؟،:;()[]{}\"'/\\|-_\t\n":
        text = text.replace(ch, " ")
    return {t for t in text.lower().split() if t}


class BloodWorkerClient:
    """Persistent NDJSON client speaking directly to the native Blood binary."""

    def __init__(self, db_path: str = ":memory:", binary: str | None = None) -> None:
        self.db_path = db_path
        self.binary = binary or _find_blood_binary()
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        if self.binary:
            self._start()

    @property
    def active(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start(self) -> None:
        if not self.binary:
            return
        self._proc = subprocess.Popen(
            [self.binary, "worker", self.db_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

    def call(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if not self.active:
                raise RuntimeError("Blood native worker is not running")
            assert self._proc and self._proc.stdin and self._proc.stdout
            self._proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()
            line = self._proc.stdout.readline()
            if not line:
                raise RuntimeError("Blood native worker closed unexpectedly")
            return json.loads(line)

    def close(self) -> None:
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    assert self._proc.stdin
                    self._proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=3)
                except Exception:
                    self._proc.kill()
            self._proc = None


class BloodGraphStore:
    """
    Native Blood-backed Graph Store (zero Rust dependency).

    Persists and indexes facts, links, GraphDSL, Memory Palace, 256-bit POPCNT
    search, and 16-shard partitioning in the compiled Blood worker process while
    exposing typed Pydantic Node/Edge, bi-temporal, ACL, and branching APIs.
    """

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._worker = BloodWorkerClient(db_path=self.db_path)
        self.backend = "blood" if self._worker.active else "blood-py"
        self._nodes: dict[str, Node] = {}
        self._edges: dict[str, Edge] = {}
        self._branches: dict[str, Branch] = {
            "main": Branch(
                id="main",
                parent_branch_id=None,
                status="active",
                description="Primary memory branch",
                created_by="system",
            )
        }

    # ------------------------------------------------------------------
    # Native Blood Direct API
    # ------------------------------------------------------------------

    def blood_call(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        if not self._worker.active:
            return None
        try:
            return self._worker.call(payload)
        except Exception:
            return None

    def blood_ask(self, question: str) -> str:
        res = self.blood_call({"cmd": "ask", "question": question})
        return str(res.get("result", "")) if res and res.get("ok") else ""

    def blood_palace(self, question: str, k: int = 5) -> list[str]:
        res = self.blood_call({"cmd": "palace", "question": question, "k": k})
        return list(res.get("result", [])) if res and res.get("ok") else []

    def blood_hybrid(self, question: str, k: int = 5) -> list[str]:
        res = self.blood_call({"cmd": "hybrid", "question": question, "k": k})
        return list(res.get("result", [])) if res and res.get("ok") else []

    def blood_route(self, question: str) -> dict[str, Any]:
        res = self.blood_call({"cmd": "route", "question": question})
        return dict(res.get("result", {})) if res and res.get("ok") else {}

    def blood_dsl(self, plan: dict[str, Any]) -> dict[str, Any]:
        res = self.blood_call({"cmd": "dsl", "plan": plan})
        return dict(res.get("result", {})) if res and res.get("ok") else {}

    def blood_shard_put(self, tenant: str, source: str, target: str) -> int:
        res = self.blood_call({"cmd": "shard_put", "tenant": tenant, "source": source, "target": target})
        return int(res.get("shard", -1)) if res and res.get("ok") else -1

    def blood_shard_neighbors(self, tenant: str, source: str) -> list[str]:
        res = self.blood_call({"cmd": "shard_neighbors", "tenant": tenant, "source": source})
        return list(res.get("result", [])) if res and res.get("ok") else []

    def blood_shard_stats(self) -> dict[str, Any]:
        res = self.blood_call({"cmd": "shard_stats"})
        return dict(res.get("result", {})) if res and res.get("ok") else {}

    def flush(self) -> None:
        self.blood_call({"cmd": "save"})

    def close(self) -> None:
        if self.db_path != ":memory:":
            self.flush()
        self._worker.close()

    # ------------------------------------------------------------------
    # Visibility & branch lineage helpers
    # ------------------------------------------------------------------

    def _branch_chain(self, branch_id: str) -> set[str]:
        chain: set[str] = set()
        cur: str | None = branch_id
        while cur and cur not in chain:
            chain.add(cur)
            br = self._branches.get(cur)
            cur = br.parent_branch_id if br else None
        return chain

    def _visible_scope(
        self,
        namespace: str,
        owner_agent_id: str,
        visibility: Visibility,
        branch_id: str,
        ctx: AgentContext,
    ) -> bool:
        if branch_id not in self._branch_chain(ctx.branch_id):
            return False
        if visibility == Visibility.GLOBAL:
            return ctx.include_global
        if visibility == Visibility.PRIVATE:
            return owner_agent_id == ctx.agent_id
        # TEAM
        return namespace in ctx.namespaces

    def _edge_active(self, edge: Edge, ctx: AgentContext) -> bool:
        if ctx.include_superseded:
            return True
        if ctx.as_of is not None:
            t = _utc(ctx.as_of)
            vf = _utc(edge.valid_from)
            vt = _utc(edge.valid_to)
            assert t is not None and vf is not None
            if vf > t:
                return False
            if vt is not None and vt <= t:
                return False
            return True
        return edge.valid_to is None and edge.invalidated_at is None and edge.superseded_by is None

    # ------------------------------------------------------------------
    # Branch management
    # ------------------------------------------------------------------

    def create_branch(
        self,
        branch_id: str,
        parent_branch_id: str = "main",
        description: str = "",
        created_by: str = "default",
        fork_timestamp: datetime | None = None,
    ) -> Branch:
        if branch_id in self._branches and self._branches[branch_id].status == "active":
            raise ValueError(f"Branch '{branch_id}' already exists")
        branch = Branch(
            id=branch_id,
            parent_branch_id=parent_branch_id,
            fork_timestamp=fork_timestamp or utc_now(),
            status="active",
            description=description,
            created_by=created_by,
            created_at=utc_now(),
        )
        self._branches[branch_id] = branch
        self.blood_call({"cmd": "fork", "branch_id": branch_id, "from_branch": parent_branch_id})
        return branch

    def get_branch(self, branch_id: str) -> Branch | None:
        return self._branches.get(branch_id)

    def list_branches(self) -> list[Branch]:
        return list(self._branches.values())

    def merge_branch(self, branch_id: str, target_branch_id: str = "main") -> dict[str, int]:
        nodes_merged = 0
        edges_merged = 0
        for n in self._nodes.values():
            if n.branch_id == branch_id:
                n.branch_id = target_branch_id
                nodes_merged += 1
        for e in self._edges.values():
            if e.branch_id == branch_id:
                e.branch_id = target_branch_id
                edges_merged += 1
        if branch_id in self._branches:
            self._branches[branch_id].status = "merged"
        self.blood_call({"cmd": "merge", "branch_id": branch_id, "into": target_branch_id})
        return {"nodes_merged": nodes_merged, "edges_merged": edges_merged}

    def discard_branch(self, branch_id: str, purge_data: bool = True) -> dict[str, int]:
        if branch_id == "main":
            raise ValueError("Cannot discard the 'main' branch")
        nodes_removed = 0
        edges_removed = 0
        if purge_data:
            drop_n = [nid for nid, n in self._nodes.items() if n.branch_id == branch_id]
            for nid in drop_n:
                del self._nodes[nid]
                nodes_removed += 1
            drop_e = [eid for eid, e in self._edges.items() if e.branch_id == branch_id]
            for eid in drop_e:
                del self._edges[eid]
                edges_removed += 1
        if branch_id in self._branches:
            self._branches[branch_id].status = "discarded"
        self.blood_call({"cmd": "discard", "branch_id": branch_id})
        return {"nodes_removed": nodes_removed, "edges_removed": edges_removed}

    # ------------------------------------------------------------------
    # Node operations
    # ------------------------------------------------------------------

    def upsert_node(self, node: Node) -> Node:
        self._nodes[node.id] = node
        if node.node_type == NodeType.EPISODE and node.summary:
            self.blood_call({"cmd": "remember", "text": node.summary.replace("\n", " "), "branch": node.branch_id})
        return node

    def get_node(self, node_id: str, ctx: AgentContext | None = None) -> Node | None:
        node = self._nodes.get(node_id)
        if not node:
            return None
        if ctx and not self._visible_scope(node.namespace, node.owner_agent_id, node.visibility, node.branch_id, ctx):
            return None
        return node

    def find_node_by_name(
        self,
        name: str,
        ctx: AgentContext,
        node_type: NodeType | None = None,
    ) -> Node | None:
        target = name.lower().strip()
        for node in self._nodes.values():
            if node.name.lower().strip() != target:
                continue
            if node_type and node.node_type != node_type:
                continue
            if self._visible_scope(node.namespace, node.owner_agent_id, node.visibility, node.branch_id, ctx):
                return node
        return None

    def list_nodes(
        self,
        ctx: AgentContext,
        node_type: NodeType | None = None,
        limit: int = 100,
    ) -> list[Node]:
        out: list[Node] = []
        for node in self._nodes.values():
            if node_type and node.node_type != node_type:
                continue
            if not self._visible_scope(node.namespace, node.owner_agent_id, node.visibility, node.branch_id, ctx):
                continue
            out.append(node)
            if len(out) >= limit:
                break
        return out

    # ------------------------------------------------------------------
    # Edge operations
    # ------------------------------------------------------------------

    def add_edge(self, edge: Edge) -> Edge:
        self._edges[edge.id] = edge
        src = self._nodes.get(edge.source_id)
        dst = self._nodes.get(edge.target_id)
        if src and dst:
            self.blood_call({"cmd": "link", "source": src.name, "target": dst.name})
        return edge

    def invalidate_edge(
        self,
        edge_id: str,
        valid_to: datetime | None = None,
        superseded_by: str | None = None,
    ) -> Edge | None:
        edge = self._edges.get(edge_id)
        if not edge:
            return None
        now = utc_now()
        edge.valid_to = valid_to or now
        edge.invalidated_at = now
        if superseded_by:
            edge.superseded_by = superseded_by
        return edge

    def resolve_and_insert_edge(
        self,
        new_edge: Edge,
        ctx: AgentContext,
        exclusive: bool = False,
        replaces_target_name: str | None = None,
    ) -> tuple[Edge, list[Edge]]:
        superseded: list[Edge] = []
        for existing in list(self._edges.values()):
            if existing.source_id != new_edge.source_id:
                continue
            if existing.branch_id != new_edge.branch_id:
                continue
            if existing.valid_to is not None or existing.invalidated_at is not None:
                continue
            tgt_node = self._nodes.get(existing.target_id)
            should_supersede = False
            if exclusive and existing.relation == new_edge.relation and existing.target_id != new_edge.target_id:
                should_supersede = True
            if replaces_target_name and tgt_node and tgt_node.name.lower() == replaces_target_name.lower():
                should_supersede = True
            if should_supersede:
                existing.valid_to = new_edge.valid_from
                existing.invalidated_at = utc_now()
                existing.superseded_by = new_edge.id
                superseded.append(existing)
        self.add_edge(new_edge)
        return new_edge, superseded

    def get_edges(
        self,
        ctx: AgentContext,
        source_id: str | None = None,
        target_id: str | None = None,
        node_id: str | None = None,
        relation: str | None = None,
        limit: int = 200,
    ) -> list[Edge]:
        out: list[Edge] = []
        rel_norm = relation.upper() if relation else None
        for edge in self._edges.values():
            if not self._visible_scope(edge.namespace, edge.owner_agent_id, edge.visibility, edge.branch_id, ctx):
                continue
            if not self._edge_active(edge, ctx):
                continue
            if source_id and edge.source_id != source_id:
                continue
            if target_id and edge.target_id != target_id:
                continue
            if node_id and edge.source_id != node_id and edge.target_id != node_id:
                continue
            if rel_norm and edge.relation.upper() != rel_norm:
                continue
            out.append(edge)
            if len(out) >= limit:
                break
        return out

    # ------------------------------------------------------------------
    # Search & Traversal
    # ------------------------------------------------------------------

    def search_nodes_fts(self, query: str, ctx: AgentContext, limit: int = 20) -> list[Node]:
        q_toks = _tokenize_simple(query)
        scored: list[tuple[int, Node]] = []
        for node in self._nodes.values():
            if not self._visible_scope(node.namespace, node.owner_agent_id, node.visibility, node.branch_id, ctx):
                continue
            hay = _tokenize_simple(f"{node.name} {node.summary}")
            overlap = len(q_toks & hay)
            if overlap > 0 or (query.lower().strip() and query.lower().strip() in node.name.lower()):
                scored.append((overlap + (2 if node.name.lower() in query.lower() else 0), node))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [n for _, n in scored[:limit]]

    def search_edges_fts(self, query: str, ctx: AgentContext, limit: int = 20) -> list[Edge]:
        q_toks = _tokenize_simple(query)
        scored: list[tuple[int, Edge]] = []
        for edge in self._edges.values():
            if not self._visible_scope(edge.namespace, edge.owner_agent_id, edge.visibility, edge.branch_id, ctx):
                continue
            if not self._edge_active(edge, ctx):
                continue
            src = self._nodes.get(edge.source_id)
            dst = self._nodes.get(edge.target_id)
            text = f"{src.name if src else ''} {edge.relation.replace('_', ' ')} {dst.name if dst else ''} {edge.fact_text}"
            overlap = len(q_toks & _tokenize_simple(text))
            if overlap > 0:
                scored.append((overlap, edge))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [e for _, e in scored[:limit]]

    def search_nodes_vector(
        self,
        query_vec: list[float],
        ctx: AgentContext,
        limit: int = 20,
        node_type: NodeType | None = None,
    ) -> list[tuple[Node, float]]:
        scored: list[tuple[Node, float]] = []
        for node in self._nodes.values():
            if node_type and node.node_type != node_type:
                continue
            if not self._visible_scope(node.namespace, node.owner_agent_id, node.visibility, node.branch_id, ctx):
                continue
            if node.embedding:
                scored.append((node, _cosine(query_vec, node.embedding)))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:limit]

    def expand_subgraph(
        self,
        seed_node_ids: list[str],
        ctx: AgentContext,
        max_hops: int = 2,
        relation: str | None = None,
        max_nodes: int = 50,
    ) -> tuple[list[Node], list[Edge]]:
        visited_nodes: dict[str, Node] = {}
        visited_edges: dict[str, Edge] = {}
        frontier: list[str] = []
        for sid in seed_node_ids:
            n = self.get_node(sid, ctx)
            if n and sid not in visited_nodes:
                visited_nodes[sid] = n
                frontier.append(sid)
        rel_norm = relation.upper() if relation else None
        for _ in range(max_hops):
            if not frontier or len(visited_nodes) >= max_nodes:
                break
            next_frontier: list[str] = []
            frontier_set = set(frontier)
            for edge in self._edges.values():
                if not self._visible_scope(edge.namespace, edge.owner_agent_id, edge.visibility, edge.branch_id, ctx):
                    continue
                if not self._edge_active(edge, ctx):
                    continue
                if rel_norm and edge.relation.upper() != rel_norm:
                    continue
                if edge.source_id in frontier_set or edge.target_id in frontier_set:
                    visited_edges[edge.id] = edge
                    for nxt in (edge.source_id, edge.target_id):
                        if nxt not in visited_nodes and len(visited_nodes) < max_nodes:
                            node = self.get_node(nxt, ctx)
                            if node:
                                visited_nodes[nxt] = node
                                next_frontier.append(nxt)
            frontier = next_frontier
        return list(visited_nodes.values()), list(visited_edges.values())

    def shortest_path(
        self,
        start_node_id: str,
        end_node_id: str,
        ctx: AgentContext,
        max_hops: int = 5,
    ) -> tuple[list[Node], list[Edge]]:
        if start_node_id == end_node_id:
            n = self.get_node(start_node_id, ctx)
            return ([n] if n else []), []
        adj: dict[str, list[tuple[str, Edge]]] = {}
        for edge in self._edges.values():
            if not self._visible_scope(edge.namespace, edge.owner_agent_id, edge.visibility, edge.branch_id, ctx):
                continue
            if not self._edge_active(edge, ctx):
                continue
            adj.setdefault(edge.source_id, []).append((edge.target_id, edge))
            adj.setdefault(edge.target_id, []).append((edge.source_id, edge))
        queue: list[tuple[str, int]] = [(start_node_id, 0)]
        parent: dict[str, tuple[str, Edge]] = {}
        seen: set[str] = {start_node_id}
        found = False
        idx = 0
        while idx < len(queue):
            cur, depth = queue[idx]
            idx += 1
            if cur == end_node_id:
                found = True
                break
            if depth >= max_hops:
                continue
            for nxt, edge in adj.get(cur, []):
                if nxt not in seen:
                    seen.add(nxt)
                    parent[nxt] = (cur, edge)
                    queue.append((nxt, depth + 1))
        if not found:
            return [], []
        path_nodes: list[Node] = []
        path_edges: list[Edge] = []
        cur = end_node_id
        while cur != start_node_id:
            node = self.get_node(cur, ctx)
            if node:
                path_nodes.append(node)
            prev, edge = parent[cur]
            path_edges.append(edge)
            cur = prev
        start_node = self.get_node(start_node_id, ctx)
        if start_node:
            path_nodes.append(start_node)
        path_nodes.reverse()
        path_edges.reverse()
        return path_nodes, path_edges

    def get_schema_hint(self, ctx: AgentContext) -> dict[str, Any]:
        nodes = self.list_nodes(ctx, limit=200)
        edges = self.get_edges(ctx, limit=200)
        return {
            "node_types": sorted({n.node_type.value for n in nodes}),
            "relations": sorted({e.relation for e in edges}),
            "sample_node_names": [n.name for n in nodes if n.node_type != NodeType.EPISODE][:60],
        }

    def stats(self, ctx: AgentContext | None = None) -> dict[str, Any]:
        native = self.blood_call({"cmd": "stats"}) or {}
        return {
            "engine": "blood",
            "blood_worker_active": self._worker.active,
            "nodes": len(self._nodes),
            "edges": len(self._edges),
            "branches": len(self._branches),
            "native_memories": native.get("memories", 0),
            "native_terms": native.get("terms", 0),
            "native_shards": native.get("shards", 16),
        }


# Backwards-compatible alias while downstream code transitions
RustGraphStore = BloodGraphStore
