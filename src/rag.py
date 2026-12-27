# -*- coding: utf-8 -*-
"""Chroma 知识库（政策文档）+ fastembed（bge-small-zh-v1.5）。"""
from __future__ import annotations

import re
from pathlib import Path

from .config import CHROMA_DIR, EMBED_MODEL, FASTEMBED_CACHE, POLICY_DIR

_COLLECTION = "helppilot_policies"
# BGE 中文 v1.5 官方建议：查询前加这句指令（对检索有帮助）
_QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："

_embedder = None
_client_singleton = None


def get_embedder():
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding

        Path(FASTEMBED_CACHE).mkdir(parents=True, exist_ok=True)
        _embedder = TextEmbedding(model_name=EMBED_MODEL, cache_dir=str(FASTEMBED_CACHE))
    return _embedder


def _client():
    # 注：本机 Chroma 的 PersistentClient 报 sqlite "unable to open database file"，
    # 这里用 EphemeralClient（内存）——知识库只有十几块，启动时重建很快。
    global _client_singleton
    if _client_singleton is None:
        import chromadb

        _client_singleton = chromadb.EphemeralClient()
    return _client_singleton


def _chunks():
    """把 data/policies/*.md 按空行切成 chunk。"""
    docs = []
    for f in sorted(POLICY_DIR.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        for i, p in enumerate(re.split(r"\n\s*\n", text)):
            p = p.strip()
            if len(p) < 20 or p.startswith("# "):
                continue
            docs.append({"id": f"{f.stem}-{i}", "source": f.name, "text": p})
    return docs


def build_kb(force: bool = False):
    client = _client()
    if force:
        try:
            client.delete_collection(_COLLECTION)
        except Exception:
            pass
    col = client.get_or_create_collection(_COLLECTION)
    if col.count() == 0:
        docs = _chunks()
        embs = [e.tolist() for e in get_embedder().passage_embed([d["text"] for d in docs])]
        col.add(
            ids=[d["id"] for d in docs],
            documents=[d["text"] for d in docs],
            embeddings=embs,
            metadatas=[{"source": d["source"]} for d in docs],
        )
    return col


def search_policy(query: str, k: int = 3) -> list[dict]:
    """检索政策文档，返回 [{text, source, id, score}]。"""
    col = build_kb()
    q = next(iter(get_embedder().query_embed([_QUERY_PREFIX + query]))).tolist()
    res = col.query(query_embeddings=[q], n_results=k)
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    ids = (res.get("ids") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]
    out = []
    for t, m, i, s in zip(docs, metas, ids, dists):
        out.append(
            {"text": t, "source": (m or {}).get("source", ""), "id": i,
             "score": round(1 - float(s), 4)}
        )
    return out
