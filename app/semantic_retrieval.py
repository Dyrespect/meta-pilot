from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from .config import settings


REPO_ROOT = Path(__file__).resolve().parent.parent


def _sha1_text(text: str) -> str:
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()


def _cosine_similarity(a: List[float], b: List[float]) -> float:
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


class DashScopeSemanticClient:
    def __init__(self) -> None:
        self.api_key = str(settings.dashscope_api_key or "").strip()
        self.base_url = str(settings.dashscope_base_url or "").strip().rstrip("/")
        self.embedding_model = str(settings.dashscope_embedding_model or "").strip()
        self.embedding_dims = int(settings.dashscope_embedding_dimensions)
        self.embedding_batch_size = int(settings.dashscope_embedding_batch_size)
        self.rerank_model = str(settings.dashscope_rerank_model or "").strip()
        self.timeout_sec = 90

    @property
    def ready(self) -> bool:
        return bool(self.api_key and self.base_url and self.embedding_model)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def embed_texts(self, texts: List[str], text_type: str = "document") -> List[List[float]]:
        if not texts:
            return []
        if not self.ready:
            raise RuntimeError("dashscope embedding not configured")

        out: List[List[float]] = []
        endpoint = f"{self.base_url}/compatible-mode/v1/embeddings"
        bsz = max(1, min(self.embedding_batch_size, 10))

        for i in range(0, len(texts), bsz):
            batch = texts[i : i + bsz]
            payload: Dict[str, Any] = {
                "model": self.embedding_model,
                "input": batch,
                "encoding_format": "float",
                "dimensions": self.embedding_dims,
            }
            if text_type:
                payload["input_type"] = str(text_type).strip().lower()
            resp = requests.post(
                endpoint,
                headers=self._headers(),
                data=json.dumps(payload, ensure_ascii=False),
                timeout=self.timeout_sec,
            )
            resp.raise_for_status()
            data = resp.json()
            rows = data.get("data", []) if isinstance(data, dict) else []
            if not isinstance(rows, list):
                raise RuntimeError("invalid embedding response")
            rows_sorted = sorted(
                [r for r in rows if isinstance(r, dict)],
                key=lambda r: int(r.get("index", 0) or 0),
            )
            for r in rows_sorted:
                vec = r.get("embedding", [])
                if not isinstance(vec, list) or not vec:
                    raise RuntimeError("empty embedding vector")
                out.append([float(x) for x in vec])
        if len(out) != len(texts):
            raise RuntimeError(f"embedding size mismatch: {len(out)} vs {len(texts)}")
        return out

    def rerank(self, *, query: str, documents: List[str], top_n: int) -> List[Dict[str, Any]]:
        if not query.strip() or not documents:
            return []
        if not self.api_key:
            return []
        endpoint = f"{self.base_url}/api/v1/services/rerank/text-rerank/text-rerank"
        payload = {
            "model": self.rerank_model,
            "input": {
                "query": query,
                "documents": documents,
            },
            "parameters": {
                "top_n": max(1, min(int(top_n), len(documents))),
                "return_documents": False,
            },
        }
        resp = requests.post(
            endpoint,
            headers=self._headers(),
            data=json.dumps(payload, ensure_ascii=False),
            timeout=self.timeout_sec,
        )
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
        output = data.get("output", {}) if isinstance(data, dict) else {}
        results = output.get("results", []) if isinstance(output, dict) else []
        if not isinstance(results, list):
            return []
        cleaned: List[Dict[str, Any]] = []
        for r in results:
            if not isinstance(r, dict):
                continue
            idx = int(r.get("index", -1) or -1)
            score = float(r.get("relevance_score", 0.0) or 0.0)
            if idx < 0:
                continue
            cleaned.append({"index": idx, "score": score})
        return cleaned


class SQLiteVectorStore:
    def __init__(self, db_path: str) -> None:
        p = Path(db_path)
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        self.db_path = p
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vectors (
                    collection TEXT NOT NULL,
                    doc_id TEXT NOT NULL,
                    text_hash TEXT NOT NULL,
                    text_value TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    dim INTEGER NOT NULL,
                    meta_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (collection, doc_id)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_vectors_collection ON vectors(collection)"
            )
            conn.commit()

    def get_hashes(self, collection: str, doc_ids: List[str]) -> Dict[str, str]:
        if not doc_ids:
            return {}
        qs = ",".join(["?"] * len(doc_ids))
        sql = f"SELECT doc_id, text_hash FROM vectors WHERE collection=? AND doc_id IN ({qs})"
        with self._connect() as conn:
            rows = conn.execute(sql, [collection, *doc_ids]).fetchall()
        out: Dict[str, str] = {}
        for r in rows:
            out[str(r["doc_id"])] = str(r["text_hash"])
        return out

    def upsert_many(self, collection: str, entries: List[Dict[str, Any]]) -> None:
        if not entries:
            return
        now = datetime.now().isoformat()
        with self._lock:
            with self._connect() as conn:
                for e in entries:
                    conn.execute(
                        """
                        INSERT INTO vectors (
                            collection, doc_id, text_hash, text_value, vector_json, dim, meta_json, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(collection, doc_id) DO UPDATE SET
                            text_hash=excluded.text_hash,
                            text_value=excluded.text_value,
                            vector_json=excluded.vector_json,
                            dim=excluded.dim,
                            meta_json=excluded.meta_json,
                            updated_at=excluded.updated_at
                        """,
                        [
                            collection,
                            str(e.get("doc_id", "")).strip(),
                            str(e.get("text_hash", "")).strip(),
                            str(e.get("text", "")),
                            json.dumps(e.get("vector", []), ensure_ascii=False),
                            int(e.get("dim", 0) or 0),
                            json.dumps(e.get("meta", {}), ensure_ascii=False),
                            now,
                        ],
                    )
                conn.commit()

    def query(
        self,
        collection: str,
        query_vector: List[float],
        top_k: int,
        allowed_doc_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        if not query_vector:
            return []
        sql = "SELECT doc_id, vector_json FROM vectors WHERE collection=?"
        params: List[Any] = [collection]
        if isinstance(allowed_doc_ids, list):
            allow = [str(x).strip() for x in allowed_doc_ids if str(x).strip()]
            # Force retrieval to current-run candidate IDs only.
            if not allow:
                return []
            qs = ",".join(["?"] * len(allow))
            sql += f" AND doc_id IN ({qs})"
            params.extend(allow)
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        scored: List[Dict[str, Any]] = []
        for r in rows:
            try:
                vec = json.loads(str(r["vector_json"]))
                if not isinstance(vec, list):
                    continue
                v = [float(x) for x in vec]
            except Exception:
                continue
            score = _cosine_similarity(query_vector, v)
            scored.append({"doc_id": str(r["doc_id"]), "recall_score": score})
        scored.sort(key=lambda x: float(x.get("recall_score", 0.0)), reverse=True)
        return scored[: max(1, top_k)]


def semantic_rank_documents(
    *,
    collection: str,
    query_text: str,
    documents: List[Dict[str, Any]],
) -> Dict[str, Any]:
    if not settings.feature_semantic_retrieval_enabled:
        return {"enabled": False, "error": "", "scores": {}}
    if not documents:
        return {"enabled": True, "error": "", "scores": {}, "indexed": 0}

    query = (query_text or "").strip()
    if not query:
        return {"enabled": True, "error": "", "scores": {}, "indexed": 0}

    client = DashScopeSemanticClient()
    if not client.ready:
        return {"enabled": False, "error": "dashscope not configured", "scores": {}}

    store = SQLiteVectorStore(settings.semantic_vector_db_path)
    max_chars = int(settings.semantic_text_max_chars)

    normalized_docs: List[Dict[str, Any]] = []
    doc_ids: List[str] = []
    for d in documents:
        doc_id = str(d.get("id", "")).strip()
        text = str(d.get("text", "")).strip()
        if not doc_id or not text:
            continue
        text = text[:max_chars]
        meta = d.get("meta", {}) if isinstance(d.get("meta", {}), dict) else {}
        normalized_docs.append({"id": doc_id, "text": text, "meta": meta})
        doc_ids.append(doc_id)
    if not normalized_docs:
        return {"enabled": True, "error": "", "scores": {}, "indexed": 0}

    existing_hash = store.get_hashes(collection, doc_ids)
    need_embed: List[Dict[str, Any]] = []
    for d in normalized_docs:
        h = _sha1_text(d["text"])
        if existing_hash.get(d["id"]) != h:
            need_embed.append({"id": d["id"], "text": d["text"], "meta": d["meta"], "hash": h})

    if need_embed:
        vecs = client.embed_texts([d["text"] for d in need_embed], text_type="document")
        entries: List[Dict[str, Any]] = []
        for d, v in zip(need_embed, vecs):
            entries.append(
                {
                    "doc_id": d["id"],
                    "text_hash": d["hash"],
                    "text": d["text"],
                    "vector": v,
                    "dim": len(v),
                    "meta": d["meta"],
                }
            )
        store.upsert_many(collection, entries)

    qvec = client.embed_texts([query], text_type="query")[0]
    recall_top_k = min(len(normalized_docs), int(settings.semantic_recall_top_k))
    recall_rows = store.query(collection, qvec, top_k=recall_top_k, allowed_doc_ids=doc_ids)
    by_id: Dict[str, Dict[str, float]] = {}
    ordered_ids: List[str] = []
    for i, r in enumerate(recall_rows):
        doc_id = str(r.get("doc_id", ""))
        recall_score = float(r.get("recall_score", 0.0))
        by_id[doc_id] = {
            "recall_score": recall_score,
            "recall_rank": float(i + 1),
            "rerank_score": 0.0,
            "rerank_rank": 0.0,
            "final_score": recall_score,
        }
        ordered_ids.append(doc_id)

    rerank_candidates = min(len(ordered_ids), int(settings.semantic_rerank_candidates))
    rerank_top_n = min(rerank_candidates, int(settings.dashscope_rerank_top_n))
    if rerank_candidates > 1 and rerank_top_n > 0:
        id_to_text = {d["id"]: d["text"] for d in normalized_docs}
        rerank_ids = ordered_ids[:rerank_candidates]
        rerank_docs = [id_to_text[i] for i in rerank_ids if i in id_to_text]
        rerank_out = client.rerank(query=query, documents=rerank_docs, top_n=rerank_top_n)
        for rr, item in enumerate(rerank_out, 1):
            idx = int(item.get("index", -1))
            if idx < 0 or idx >= len(rerank_ids):
                continue
            doc_id = rerank_ids[idx]
            if doc_id not in by_id:
                continue
            rs = float(item.get("score", 0.0))
            by_id[doc_id]["rerank_score"] = rs
            by_id[doc_id]["rerank_rank"] = float(rr)
            # Rerank dominates; recall score is retained for tie-break / fallback.
            by_id[doc_id]["final_score"] = rs * 0.7 + by_id[doc_id]["recall_score"] * 0.3

    return {
        "enabled": True,
        "error": "",
        "scores": by_id,
        "indexed": len(normalized_docs),
        "embedded_new": len(need_embed),
        "embedded_reused": max(0, len(normalized_docs) - len(need_embed)),
        "recall_top_k": recall_top_k,
        "rerank_candidates": rerank_candidates,
        "rerank_top_n": rerank_top_n,
        "embedding_model": client.embedding_model,
        "rerank_model": client.rerank_model,
    }
