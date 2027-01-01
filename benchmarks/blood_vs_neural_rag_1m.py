"""
Real 1,000,000-record benchmark: Blood Memless vs Full Neural-Embedding RAG
(sentence-transformers/all-MiniLM-L6-v2, 384-dim on CUDA + FAISS FlatIP & IVF).

Reproduces the exact 200 deterministic key queries and 200 deterministic
kDefinition gloss queries from blood/million.blood and blood/retrieval.blood
against the SHA-256 verified Unicode Unihan 15.1.0 1M-record corpus.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import faiss
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

EXPECTED_SHA256 = "170308ea6866f9762c31e193090e8d9c7ba5bb14139dc0ac48cd09636aa6f544"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def pct(samples_ns: list[int], p: int) -> float:
    s = sorted(samples_ns)
    idx = max(0, (len(s) * p - 1) // 100)
    return round(s[idx] / 1000.0, 3)  # microseconds


def tokenize_gloss(text: str) -> list[str]:
    clean = text.lower()
    for ch in ".,?؟،!:\t":
        clean = clean.replace(ch, " ")
    return clean.split()


def main() -> None:
    unihan_path = Path(os.environ["TEMP"]) / "unihan_data" / "unihan.tsv"
    if not unihan_path.exists():
        raise FileNotFoundError(f"Missing {unihan_path}")

    raw_bytes = unihan_path.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    assert sha == EXPECTED_SHA256, f"SHA mismatch: {sha}"
    rows = [line for line in raw_bytes.decode("utf-8").splitlines() if line]
    assert len(rows) == 1_000_000, f"Expected 1M rows, got {len(rows)}"

    # Exact deterministic query sets matching blood/million.blood & blood/retrieval.blood
    key_indices = [(j * 7919 + 12345) % 1_000_000 for j in range(212)]
    key_queries = []
    for i in key_indices:
        parts = rows[i].split("\t")
        key_queries.append((i, f"{parts[0]} {parts[1]}"))

    gloss_pool = []
    for i, r in enumerate(rows):
        if "\tkDefinition\t" in r:
            parts = r.split("\t")
            toks = tokenize_gloss(parts[2])
            if len(toks) >= 5 and "U+" not in parts[2]:
                gloss_pool.append(i)
    assert len(gloss_pool) >= 212
    gloss_queries = []
    for j in range(212):
        i = gloss_pool[j * len(gloss_pool) // 212]
        parts = rows[i].split("\t")
        toks = tokenize_gloss(parts[2])
        gloss_queries.append((i, f"{toks[0]} {toks[2]} {toks[4]}"))

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Device: {device} | Model: {MODEL_NAME} | Corpus: {len(rows):,} rows | SHA verified")
    model = SentenceTransformer(MODEL_NAME, device=device)
    if device == "cuda":
        model.half()

    # Format corpus text for neural encoder (replace tab with space)
    docs = [r.replace("\t", " ") for r in rows]

    # Encode in streaming chunks directly into a pre-allocated float32 matrix for FAISS
    dim = model.get_sentence_embedding_dimension()
    emb_matrix = np.empty((len(docs), dim), dtype=np.float32)
    chunk_size = 50_000
    t0 = time.perf_counter()
    for start in range(0, len(docs), chunk_size):
        end = min(start + chunk_size, len(docs))
        vec = model.encode(
            docs[start:end],
            batch_size=1024 if device == "cuda" else 128,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        emb_matrix[start:end] = vec.astype(np.float32, copy=False)
        elapsed = time.perf_counter() - t0
        rate = end / elapsed
        print(f"  encoded {end:>7,}/{len(docs):,} ({rate:,.0f} docs/s, {elapsed:.1f}s)")
    encode_s = time.perf_counter() - t0
    raw_emb_mb = round(emb_matrix.nbytes / (1024 * 1024), 2)
    print(f"Total encoding time: {encode_s:.2f}s | float32 matrix: {raw_emb_mb} MB")

    # Build FAISS IndexFlatIP (exact dense neural cosine)
    t_flat = time.perf_counter()
    flat_index = faiss.IndexFlatIP(dim)
    flat_index.add(emb_matrix)
    flat_build_s = round(time.perf_counter() - t_flat, 3)

    # Build FAISS IndexIVFFlat (production ANN RAG, nlist=1024, nprobe=16)
    t_ivf = time.perf_counter()
    quantizer = faiss.IndexFlatIP(dim)
    ivf_index = faiss.IndexIVFFlat(quantizer, dim, 1024, faiss.METRIC_INNER_PRODUCT)
    ivf_index.train(emb_matrix[:100_000])
    ivf_index.add(emb_matrix)
    ivf_index.nprobe = 16
    ivf_build_s = round(time.perf_counter() - t_ivf, 3)

    # Build FAISS IndexBinaryFlat (1-bit quantized 384-bit real neural embeddings = 48 B/vec!)
    t_bin = time.perf_counter()
    bin_bytes = np.packbits((emb_matrix > 0).astype(np.uint8), axis=1)
    bin_index = faiss.IndexBinaryFlat(dim)
    bin_index.add(bin_bytes)
    bin_build_s = round(time.perf_counter() - t_bin, 3)
    bin_mb = round(bin_bytes.nbytes / (1024 * 1024), 2)

    results: dict = {
        "corpus": {
            "name": "Unicode Unihan 15.1.0",
            "records": 1_000_000,
            "sha256": sha,
            "queries_per_task": 200,
            "warmup_queries": 12,
        },
        "hardware": {
            "device": device,
            "gpu": torch.cuda.get_device_name(0) if device == "cuda" else None,
            "cpu_threads": os.cpu_count(),
        },
        "embedding_model": {
            "name": MODEL_NAME,
            "dim": dim,
            "encode_1m_seconds": round(encode_s, 2),
            "docs_per_sec": round(len(docs) / encode_s, 1),
            "float32_matrix_mb": raw_emb_mb,
            "binary_1bit_mb": bin_mb,
        },
        "index_build_seconds": {
            "faiss_flat_ip": flat_build_s,
            "faiss_ivf_flat_1024_p16": ivf_build_s,
            "faiss_binary_1bit": bin_build_s,
        },
        "benchmarks": {},
    }

    for task_name, queries in [("key", key_queries), ("gloss", gloss_queries)]:
        q_texts = [q for _, q in queries]
        q_vecs = model.encode(
            q_texts,
            batch_size=64,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        ).astype(np.float32)
        q_bin = np.packbits((q_vecs > 0).astype(np.uint8), axis=1)

        task_res = {}
        for label, index, is_bin in [
            ("rag_faiss_flat_ip_384d", flat_index, False),
            ("rag_faiss_ivf_1024_p16", ivf_index, False),
            ("rag_faiss_binary_1bit_384b", bin_index, True),
        ]:
            lat_ns: list[int] = []
            hit1 = 0
            hit5 = 0
            for j, (target_id, _) in enumerate(queries):
                qv = q_bin[j : j + 1] if is_bin else q_vecs[j : j + 1]
                t = time.perf_counter_ns()
                _, ids = index.search(qv, 5)
                dt = time.perf_counter_ns() - t
                if j >= 12:
                    lat_ns.append(dt)
                    top5 = ids[0].tolist()
                    if top5[0] == target_id:
                        hit1 += 1
                    if target_id in top5:
                        hit5 += 1
            task_res[label] = {
                "p50_us": pct(lat_ns, 50),
                "p95_us": pct(lat_ns, 95),
                "p99_us": pct(lat_ns, 99),
                "top1": hit1,
                "hit5": hit5,
                "total": 200,
            }
            print(f"[{task_name}] {label}: p50={task_res[label]['p50_us']}us top1={hit1}/200 hit5={hit5}/200")
        results["benchmarks"][task_name] = task_res

    out_path = Path(__file__).resolve().parent.parent / "blood" / "results" / "neural_rag_1m.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
