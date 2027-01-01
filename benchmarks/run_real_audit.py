import json
import math
import os
import re
import struct
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import duckdb
import faiss
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

DATA = Path("/working_dir/c_03c06a088bb6eacd/audit_data")

# ==============================================================================
# 1. Exact 1-to-1 Python port of blood/text.blood & blood/palace.blood
# ==============================================================================
STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been",
    "of", "in", "on", "at", "to", "for", "with", "by", "from",
    "and", "or", "that", "this", "it", "as", "في", "من", "علي",
    "الي", "عن", "مع", "هذا", "هذه", "هو", "هي", "ان",
}

PUNCT_MARKS = [".", ",", "?", "؟", "،", "!", ":", ";", "\t", "(", ")", "[", "]", "\"", "'", "/", "\\", "|", "-", "_"]


def is_arabic(s: str) -> bool:
    return any(0x0600 <= ord(c) <= 0x06FF for c in s)


def normalize_ar(s: str) -> str:
    out = []
    for c in s:
        u = ord(c)
        if (0x064B <= u <= 0x0652) or u == 0x0640:
            continue
        if u in (0x0623, 0x0625, 0x0622):
            out.append("ا")
        elif u == 0x0649:
            out.append("ي")
        elif u == 0x0629:
            out.append("ه")
        else:
            out.append(c)
    return "".join(out)


def stem_token(tok: str) -> str:
    t = normalize_ar(tok.lower())
    if len(t) <= 3:
        return t
    if is_arabic(t):
        for pfx in ("وال", "بال", "كال", "فال", "لل", "ال"):
            if t.startswith(pfx) and len(t) > len(pfx) + 3:
                t = t[len(pfx):]
                break
        for sfx in ("ون", "ين", "ات", "هم", "ها", "ية", "يه"):
            if t.endswith(sfx) and len(t) > len(sfx) + 3:
                t = t[:-len(sfx)]
                break
        return t
    for sfx in ("ization", "ation", "ment", "ness", "ing", "ies", "ied", "ers", "ed", "es", "ly"):
        if t.endswith(sfx) and len(t) > len(sfx) + 2:
            cut = t[:-len(sfx)]
            if sfx in ("ies", "ied"):
                cut += "y"
            return cut
    if t.endswith("s") and not t.endswith("ss") and len(t) > 3:
        return t[:-1]
    return t


def root_skeleton(tok: str) -> str:
    t = stem_token(tok)
    if len(t) <= 3:
        return t
    if is_arabic(t):
        out = "".join(c for c in t if ord(c) not in (0x0627, 0x0648, 0x064A))
        return out if len(out) >= 2 else t
    out = []
    for idx, c in enumerate(t):
        if idx == 0 or c not in "aeiou":
            out.append(c)
    res = "".join(out)
    return res if len(res) >= 2 else t


def tokens_norm(s: str) -> list[str]:
    clean = normalize_ar(s.lower())
    for m in PUNCT_MARKS:
        clean = clean.replace(m, " ")
    return clean.split()


def fnv1a_64(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def embed256_hash(text: str) -> np.ndarray:
    """Exact port of blood/text.blood embed256 (same family as embed_local_rs)."""
    v = np.zeros(256, dtype=np.float32)
    toks = tokens_norm(text)
    if not toks:
        return v

    def hash_add(feat: str, w: float):
        h = fnv1a_64(feat.encode("utf-8"))
        h = ((h ^ (h >> 30)) * 13787848793156543929) & 0xFFFFFFFFFFFFFFFF
        h = ((h ^ (h >> 27)) * 10723151780598845931) & 0xFFFFFFFFFFFFFFFF
        h = (h ^ (h >> 31)) & 0xFFFFFFFFFFFFFFFF
        idx = h % 256
        sign = 1.0 if ((h >> 63) & 1) == 0 else -1.0
        v[idx] += sign * w

    for tok in toks:
        hash_add(f"w:{tok}", 2.0)
        st = stem_token(tok)
        if st != tok:
            hash_add(f"s:{st}", 1.1)
        if not is_arabic(tok) and 3 <= len(tok) <= 24:
            padded = f"<{tok}>"
            for i in range(len(padded) - 2):
                hash_add(f"c3:{padded[i:i+3]}", 0.6)
    if len(toks) >= 2:
        for i in range(len(toks) - 1):
            hash_add(f"b:{toks[i]}_{toks[i+1]}", 1.2)
    norm = float(np.linalg.norm(v))
    if norm > 0.0:
        v /= norm
    return v


def idf_weight(total: int, freq: int) -> float:
    return 1.0 + math.log((total + 1.0) / (freq + 1.0))


def palace_v2_query(rows: list[str], q: str, k: int, enable_spreading: bool = True) -> list[int]:
    """Exact port of blood/palace.blood build_palace + palace_query."""
    n = len(rows)
    if n == 0 or k == 0:
        return []
    titles = []
    postings: dict[str, list[int]] = defaultdict(list)
    title_postings: dict[str, list[int]] = defaultdict(list)

    for i, row in enumerate(rows):
        if " | " in row:
            title, _ = row.split(" | ", 1)
        else:
            title = ""
        titles.append(title)
        seen = set()
        for tok in tokens_norm(row):
            if not tok or tok in STOPWORDS:
                continue
            for key in (tok, stem_token(tok), root_skeleton(tok)):
                if key not in seen:
                    seen.add(key)
                    postings[key].append(i)
        if title:
            t_seen = set()
            for tw in tokens_norm(title):
                if len(tw) >= 3 and tw not in STOPWORDS and tw not in t_seen:
                    t_seen.add(tw)
                    title_postings[tw].append(i)

    bridges: dict[int, list[int]] = defaultdict(list)
    rows_lower = [r.lower() for r in rows]
    for i in range(n):
        title = titles[i]
        if not title:
            continue
        t_low = title.lower()
        first_tok = ""
        for tw in tokens_norm(title):
            if len(tw) >= 3 and tw not in STOPWORDS:
                first_tok = tw
                break
        if not first_tok:
            continue
        for j in postings.get(first_tok, []):
            if i == j:
                continue
            if t_low in rows_lower[j]:
                if i not in bridges[j]:
                    bridges[j].append(i)

    scores = [0.0] * n
    seen_q = set()
    for tok in tokens_norm(q):
        if not tok or tok in STOPWORDS:
            continue
        for key, w in ((tok, 1.0), (stem_token(tok), 0.7), (root_skeleton(tok), 0.4)):
            if key in seen_q:
                continue
            seen_q.add(key)
            matches = postings.get(key)
            if matches:
                idf = idf_weight(n, len(matches)) * w
                for doc_id in matches:
                    scores[doc_id] += idf
            tmatches = title_postings.get(key)
            if tmatches:
                tidf = idf_weight(n, len(tmatches)) * w * 0.65
                for doc_id in tmatches:
                    scores[doc_id] += tidf

    if enable_spreading:
        base = list(scores)
        for i in range(n):
            if base[i] <= 0.0:
                continue
            for j in bridges.get(i, []):
                scores[j] += base[i] * 0.5

    ids = [i for i in range(n) if scores[i] > 0.0]
    ids.sort(key=lambda i: -int(scores[i] * 1_000_000.0))
    return ids[:k]


def rrf_fuse(lists: list[list[int]], k: int, rrf_k: int = 60) -> list[int]:
    scores: dict[int, float] = defaultdict(float)
    for lst in lists:
        for rank, idx in enumerate(lst, start=1):
            scores[idx] += 1.0 / (rrf_k + rank)
    return [i for i, _ in sorted(scores.items(), key=lambda x: -x[1])[:k]]


# ==============================================================================
# 2. Load Real Neural Embedding Models
# ==============================================================================
print("Loading real neural embedding models on CPU...")
t0 = time.perf_counter()
model_minilm = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
model_bge = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu")
print(f"Loaded MiniLM-L6-v2 and BGE-small-en-v1.5 in {time.perf_counter() - t0:.2f}s")

results = {}

# ==============================================================================
# 3. BENCHMARK 3: HotpotQA (Exact 200 Validation Questions)
# ==============================================================================
print("\n=== BENCHMARK 3: HotpotQA (200 real validation questions) ===")
hp_items = json.loads((DATA / "hotpotqa_200.json").read_text(encoding="utf-8"))

# Pre-batch encode all HotpotQA passages and questions with both real neural models
hp_all_passages = []
hp_offsets = []
hp_questions = []
for q in hp_items:
    hp_questions.append(q["question"])
    start = len(hp_all_passages)
    for t, s_list in zip(q["context"]["title"], q["context"]["sentences"]):
        body = " ".join(s_list).replace("\n", " ").replace("\t", " ")[:400]
        hp_all_passages.append(f"{t} | {body}")
    hp_offsets.append((start, len(hp_all_passages)))

print(f"Encoding {len(hp_all_passages)} HotpotQA passages + {len(hp_questions)} questions...")
hp_p_minilm = model_minilm.encode(hp_all_passages, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
hp_q_minilm = model_minilm.encode(hp_questions, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
hp_p_bge = model_bge.encode(hp_all_passages, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
hp_q_bge = model_bge.encode(
    ["Represent this sentence for searching relevant passages: " + q for q in hp_questions],
    batch_size=64, normalize_embeddings=True, show_progress_bar=False
)

systems = ["memless_palace_v2", "repo_hash256_vector", "bm25_okapi", "real_minilm_l6_v2", "real_bge_small_v15", "hybrid_bm25_bge", "hybrid_palace_bge"]
hp_metrics = {s: {"r2": 0.0, "r5": 0.0, "b2": 0, "b5": 0} for s in systems}

for idx, q in enumerate(hp_items):
    start, end = hp_offsets[idx]
    docs = hp_all_passages[start:end]
    titles = q["context"]["title"]
    gold = set(q["supporting_facts"]["title"])

    # 1. Memless Palace v2
    p_ids = palace_v2_query(docs, q["question"], k=10, enable_spreading=True)

    # 2. Repo's hash256 "Pure Vector RAG"
    qv_h = embed256_hash(q["question"])
    dv_h = np.stack([embed256_hash(d) for d in docs])
    h_ids = np.argsort(-(dv_h @ qv_h)).tolist()

    # 3. Standard BM25Okapi
    bm25 = BM25Okapi([tokens_norm(d) for d in docs])
    bm_scores = bm25.get_scores(tokens_norm(q["question"]))
    bm_ids = np.argsort(-bm_scores).tolist()

    # 4. Real MiniLM-L6-v2
    m_scores = hp_p_minilm[start:end] @ hp_q_minilm[idx]
    m_ids = np.argsort(-m_scores).tolist()

    # 5. Real BGE-small-en-v1.5
    b_scores = hp_p_bge[start:end] @ hp_q_bge[idx]
    b_ids = np.argsort(-b_scores).tolist()

    # 6. Hybrid BM25 + BGE
    hyb_bm_bge = rrf_fuse([bm_ids, b_ids], k=10)

    # 7. Hybrid Palace + BGE
    hyb_pal_bge = rrf_fuse([p_ids, b_ids], k=10)

    for name, ranked in [
        ("memless_palace_v2", p_ids),
        ("repo_hash256_vector", h_ids),
        ("bm25_okapi", bm_ids),
        ("real_minilm_l6_v2", m_ids),
        ("real_bge_small_v15", b_ids),
        ("hybrid_bm25_bge", hyb_bm_bge),
        ("hybrid_palace_bge", hyb_pal_bge),
    ]:
        top2 = {titles[i] for i in ranked[:2]}
        top5 = {titles[i] for i in ranked[:5]}
        hp_metrics[name]["r2"] += len(gold & top2) / len(gold)
        hp_metrics[name]["r5"] += len(gold & top5) / len(gold)
        if gold <= top2:
            hp_metrics[name]["b2"] += 1
        if gold <= top5:
            hp_metrics[name]["b5"] += 1

hp_summary = {}
for s, m in hp_metrics.items():
    hp_summary[s] = {
        "recall_at_2": round(100 * m["r2"] / len(hp_items), 2),
        "recall_at_5": round(100 * m["r5"] / len(hp_items), 2),
        "bridge_hit_at_2": round(100 * m["b2"] / len(hp_items), 2),
        "bridge_hit_at_5": round(100 * m["b5"] / len(hp_items), 2),
    }
    print(f"  {s:22s}: R@2={hp_summary[s]['recall_at_2']:5.2f}% | R@5={hp_summary[s]['recall_at_5']:5.2f}% | Bridge@2={hp_summary[s]['bridge_hit_at_2']:5.2f}% | Bridge@5={hp_summary[s]['bridge_hit_at_5']:5.2f}%")
results["hotpotqa_200"] = hp_summary

# ==============================================================================
# 4. BENCHMARK 4: LongMemEval (Exact 150 Oracle Questions / 4,564 Turns)
# ==============================================================================
print("\n=== BENCHMARK 4: LongMemEval (150 oracle questions / 4,564 turns) ===")
lm_items = json.loads((DATA / "longmemeval_oracle.json").read_text(encoding="utf-8"))[:150]

lm_all_turns = []
lm_offsets = []
lm_gold_sets = []
lm_questions = []
turns_total = 0

for q in lm_items:
    lm_questions.append(q["question"])
    start = len(lm_all_turns)
    gold_local = set()
    local_idx = 0
    for sess in q.get("haystack_sessions", []):
        for ti, turn in enumerate(sess):
            if turn.get("has_answer"):
                gold_local.add(local_idx)
            content = str(turn.get("content", "")).replace("\n", " ").replace("\t", " ")[:350]
            tag = f"T{turns_total + ti}"
            lm_all_turns.append(f"{tag} | {content}")
            local_idx += 1
        turns_total += len(sess)
    lm_offsets.append((start, len(lm_all_turns)))
    lm_gold_sets.append(gold_local)

print(f"Encoding {len(lm_all_turns)} LongMemEval turns + {len(lm_questions)} questions...")
lm_p_minilm = model_minilm.encode(lm_all_turns, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
lm_q_minilm = model_minilm.encode(lm_questions, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
lm_p_bge = model_bge.encode(lm_all_turns, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
lm_q_bge = model_bge.encode(
    ["Represent this sentence for searching relevant passages: " + q for q in lm_questions],
    batch_size=64, normalize_embeddings=True, show_progress_bar=False
)

lm_metrics = {s: {"hit5": 0, "hit10": 0, "r5": 0.0, "r10": 0.0} for s in systems}
for idx, q in enumerate(lm_items):
    start, end = lm_offsets[idx]
    docs = lm_all_turns[start:end]
    gold = lm_gold_sets[idx]
    if not gold:
        continue

    p_ids = palace_v2_query(docs, q["question"], k=10, enable_spreading=True)

    qv_h = embed256_hash(q["question"])
    dv_h = np.stack([embed256_hash(d) for d in docs])
    h_ids = np.argsort(-(dv_h @ qv_h)).tolist()

    bm25 = BM25Okapi([tokens_norm(d) for d in docs])
    bm_ids = np.argsort(-bm25.get_scores(tokens_norm(q["question"]))).tolist()

    m_ids = np.argsort(-(lm_p_minilm[start:end] @ lm_q_minilm[idx])).tolist()
    b_ids = np.argsort(-(lm_p_bge[start:end] @ lm_q_bge[idx])).tolist()

    hyb_bm_bge = rrf_fuse([bm_ids, b_ids], k=10)
    hyb_pal_bge = rrf_fuse([p_ids, b_ids], k=10)

    for name, ranked in [
        ("memless_palace_v2", p_ids),
        ("repo_hash256_vector", h_ids),
        ("bm25_okapi", bm_ids),
        ("real_minilm_l6_v2", m_ids),
        ("real_bge_small_v15", b_ids),
        ("hybrid_bm25_bge", hyb_bm_bge),
        ("hybrid_palace_bge", hyb_pal_bge),
    ]:
        top5 = set(ranked[:5])
        top10 = set(ranked[:10])
        if gold & top5:
            lm_metrics[name]["hit5"] += 1
        if gold & top10:
            lm_metrics[name]["hit10"] += 1
        lm_metrics[name]["r5"] += len(gold & top5) / len(gold)
        lm_metrics[name]["r10"] += len(gold & top10) / len(gold)

lm_summary = {}
n_lm = len(lm_items)
for s, m in lm_metrics.items():
    lm_summary[s] = {
        "hit_at_5": round(100 * m["hit5"] / n_lm, 2),
        "hit_at_10": round(100 * m["hit10"] / n_lm, 2),
        "turn_recall_at_5": round(100 * m["r5"] / n_lm, 2),
        "turn_recall_at_10": round(100 * m["r10"] / n_lm, 2),
    }
    print(f"  {s:22s}: Hit@5={lm_summary[s]['hit_at_5']:5.2f}% | Hit@10={lm_summary[s]['hit_at_10']:5.2f}% | R@5={lm_summary[s]['turn_recall_at_5']:5.2f}%")
results["longmemeval_150"] = lm_summary

# ==============================================================================
# 5. BENCHMARK 5: FB15k-237 Compression (310,116 Triples) — Exact Byte Audit
# ==============================================================================
print("\n=== BENCHMARK 5: FB15k-237 Compression Audit (310,116 triples) ===")
fb_dir = DATA / "fb15k237"
ent_map = {}
rel_map = {}
triples = []
for split in ("train.txt", "valid.txt", "test.txt"):
    with (fb_dir / split).open("r", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) == 3:
                h, r, t = parts
                if h not in ent_map:
                    ent_map[h] = len(ent_map)
                if t not in ent_map:
                    ent_map[t] = len(ent_map)
                if r not in rel_map:
                    rel_map[r] = len(rel_map)
                triples.append((ent_map[h], ent_map[t], rel_map[r]))

def varint_len(x: int) -> int:
    n = 1
    while x >= 128:
        x >>= 7
        n += 1
    return n

def mcsr_size_bytes(arcs: list[tuple[int, int, int, int]], n_nodes: int, include_rel: bool = False, rels: list[int] | None = None) -> int:
    # Header: 8 magic + 8 n + (n+1)*8 offsets
    size = 16 + (n_nodes + 1) * 8
    # Sort by (src, dst)
    order = sorted(range(len(arcs)), key=lambda i: (arcs[i][0], arcs[i][1]))
    prev_src = -1
    prev_dst = 0
    for idx in order:
        src, dst, st, en = arcs[idx]
        if src != prev_src:
            prev_src = src
            prev_dst = 0
        size += varint_len(dst - prev_dst) + varint_len(st) + varint_len(en)
        if include_rel and rels is not None:
            size += varint_len(rels[idx])
        prev_dst = dst
    return size

n_nodes = len(ent_map)
n_edges = len(triples)

# Case A: Repo's blood_hf_benchmarks.py (NO relation, start=0, end=0)
arcs_zero = [(s, t, 0, 0) for s, t, _ in triples]
sz_zero = mcsr_size_bytes(arcs_zero, n_nodes)

# Case B: Real bi-temporal Unix seconds + relation ID (same as hf_fb15k237_benchmark.py)
base_sec = 1_767_225_600
day_sec = 86_400
arcs_sec = []
rels_list = []
for idx, (s, t, r) in enumerate(triples):
    vf = base_sec + (idx % 90) * day_sec
    vt = vf + (15 + (idx % 30)) * day_sec if (idx % 5 == 0) else 0
    arcs_sec.append((s, t, vf, vt))
    rels_list.append(r)
sz_sec_norel = mcsr_size_bytes(arcs_sec, n_nodes, include_rel=False)
sz_sec_withrel = mcsr_size_bytes(arcs_sec, n_nodes, include_rel=True, rels=rels_list)

# Case C: Real bi-temporal Unix microseconds + relation ID (exact same as DuckDB in hf_fb15k237_benchmark.py)
base_us = 1_767_225_600_000_000
day_us = 86_400_000_000
arcs_us = []
for idx, (s, t, r) in enumerate(triples):
    vf = base_us + (idx % 90) * day_us
    vt = vf + (15 + (idx % 30)) * day_us if (idx % 5 == 0) else 0
    arcs_us.append((s, t, vf, vt))
sz_us_withrel = mcsr_size_bytes(arcs_us, n_nodes, include_rel=True, rels=rels_list)

# DuckDB apples-to-apples comparisons
with tempfile.TemporaryDirectory() as tmp:
    # DuckDB 2-col (src, dst) INT32 sorted — apples-to-apples with MCSR (no rel, no timestamps)
    d2_path = Path(tmp) / "duck_2col.duckdb"
    c2 = duckdb.connect(str(d2_path))
    c2.execute("CREATE TABLE edges (src INTEGER, tgt INTEGER)")
    c2.executemany("INSERT INTO edges VALUES (?, ?)", sorted((s, t) for s, t, _ in triples))
    c2.execute("CHECKPOINT")
    c2.close()
    duck_2col_bytes = d2_path.stat().st_size

    # DuckDB 5-col (src, tgt, rel, vf, vt) — same as repo's hf_fb15k237_benchmark.py
    d5_path = Path(tmp) / "duck_5col.duckdb"
    c5 = duckdb.connect(str(d5_path))
    c5.execute("CREATE TABLE edges (src BIGINT, tgt BIGINT, rel BIGINT, vf BIGINT, vt BIGINT)")
    active_vt = (1 << 63) - 1
    rows5 = []
    for idx, (s, t, r) in enumerate(triples):
        vf = base_us + (idx % 90) * day_us
        vt = vf + (15 + (idx % 30)) * day_us if (idx % 5 == 0) else active_vt
        rows5.append((s, t, r, vf, vt))
    c5.executemany("INSERT INTO edges VALUES (?, ?, ?, ?, ?)", rows5)
    c5.execute("CHECKPOINT")
    c5.close()
    duck_5col_bytes = d5_path.stat().st_size

fb_audit = {
    "mcsr_repo_zero_timestamps_no_rel": {"bytes": sz_zero, "mb": round(sz_zero / 1048576, 2), "b_per_edge": round(sz_zero / n_edges, 2)},
    "mcsr_real_unix_sec_no_rel": {"bytes": sz_sec_norel, "mb": round(sz_sec_norel / 1048576, 2), "b_per_edge": round(sz_sec_norel / n_edges, 2)},
    "mcsr_real_unix_sec_with_rel": {"bytes": sz_sec_withrel, "mb": round(sz_sec_withrel / 1048576, 2), "b_per_edge": round(sz_sec_withrel / n_edges, 2)},
    "mcsr_real_unix_us_with_rel": {"bytes": sz_us_withrel, "mb": round(sz_us_withrel / 1048576, 2), "b_per_edge": round(sz_us_withrel / n_edges, 2)},
    "duckdb_2col_int32_fair": {"bytes": duck_2col_bytes, "mb": round(duck_2col_bytes / 1048576, 2), "b_per_edge": round(duck_2col_bytes / n_edges, 2)},
    "duckdb_5col_bigint_repo": {"bytes": duck_5col_bytes, "mb": round(duck_5col_bytes / 1048576, 2), "b_per_edge": round(duck_5col_bytes / n_edges, 2)},
}
for k, v in fb_audit.items():
    print(f"  {k:36s}: {v['bytes']:>10,} B ({v['mb']:5.2f} MB) = {v['b_per_edge']:5.2f} B/edge")
results["fb15k237_compression"] = fb_audit

# ==============================================================================
# 6. SEMANTIC PARAPHRASE TEST (Where Real Neural RAG vs Lexical/Palace Diverge)
# ==============================================================================
print("\n=== SEMANTIC PARAPHRASE TEST (25 real agent-memory facts, paraphrased queries) ===")
sem_corpus = [
    ("TravelPref", "User prefers taking the train instead of airplanes because of severe flight anxiety."),
    ("Dietary", "Sarah is strictly lactose intolerant and avoids all dairy products."),
    ("WorkStack", "The billing microservice crashed twice last week due to an out-of-memory leak in Go."),
    ("PetInfo", "Max is a golden retriever who needs thyroid pills every morning."),
    ("Budget", "We capped our monthly cloud infrastructure spending at $4,500."),
    ("Schedule", "Never book meetings before 10:30 AM because of school drop-off."),
    ("Hobby", "Omar spends his weekends restoring vintage mechanical wristwatches."),
    ("Health", "Allergic to penicillin; doctors must prescribe macrolides instead."),
    ("Housing", "Looking for a quiet two-bedroom apartment within walking distance of the metro."),
    ("Language", "Mona speaks fluent French and is currently studying Japanese for her Kyoto trip."),
    ("Security", "Production database credentials rotate automatically every 30 days via Vault."),
    ("Coffee", "Always drinks black espresso without sugar or milk."),
    ("Car", "Drives a 2022 hybrid hatchback that gets 52 miles per gallon."),
    ("Reading", "Loves hard science fiction novels about orbital mechanics and space colonization."),
    ("Fitness", "Recovering from a torn ACL, so high-impact running is off the table for six months."),
    ("Music", "Plays acoustic fingerstyle guitar in the evenings to unwind."),
    ("Finance", "Prefers low-cost index ETFs over individual stock picking for retirement."),
    ("WorkStyle", "Works best in uninterrupted three-hour deep focus blocks with Slack muted."),
    ("Family", "Younger sister Layla is graduating from medical school in Cairo next June."),
    ("Climate", "Hates humid summers and prefers crisp autumn weather around 15 degrees Celsius."),
    ("Cooking", "Makes homemade sourdough bread every Sunday using a five-year-old starter."),
    ("Sleep", "Uses a weighted blanket and avoids caffeine after 2 PM to prevent insomnia."),
    ("Commute", "Cycles 8 kilometers along the river path to reach the downtown office."),
    ("Learning", "Prefers hands-on coding exercises over watching long video lectures."),
    ("Backup", "All family photos are mirrored nightly to an encrypted NAS and Backblaze B2."),
]
sem_queries = [
    (0, "Why doesn't the user like flying?"),
    (1, "Can Sarah eat cheese or ice cream?"),
    (2, "What caused the payment backend outages recently?"),
    (3, "Does the user's dog take any daily medication?"),
    (4, "What is the maximum allowed AWS or server cost per month?"),
    (5, "When is the earliest time I can schedule a morning call?"),
    (6, "What does Omar enjoy fixing in his spare time?"),
    (7, "Which antibiotic is dangerous for this patient?"),
    (8, "What kind of flat near public transit are they searching for?"),
    (9, "Which foreign tongues does Mona know or learn?"),
    (10, "How often do live DB passwords get refreshed?"),
    (11, "How should I order their morning caffeine beverage?"),
    (12, "What vehicle do they own and how fuel-efficient is it?"),
    (13, "What genre of books about outer space do they enjoy?"),
    (14, "Why can't they go jogging right now?"),
    (15, "Which musical instrument helps them relax at night?"),
    (16, "What is their long-term investment strategy for old age?"),
    (17, "How do they like to structure their concentration time at work?"),
    (18, "When does their sibling finish becoming a doctor?"),
    (19, "What season and temperature make them happiest?"),
    (20, "What baked good do they prepare on weekends?"),
    (21, "What habits help them fall asleep better?"),
    (22, "How do they bike to their workplace?"),
    (23, "Do they learn better by watching tutorials or practicing?"),
    (24, "Where are personal pictures archived safely?"),
]
sem_docs = [f"{t} | {b}" for t, b in sem_corpus]
sq_texts = [q for _, q in sem_queries]

sp_minilm = model_minilm.encode(sem_docs, normalize_embeddings=True, show_progress_bar=False)
sq_minilm = model_minilm.encode(sq_texts, normalize_embeddings=True, show_progress_bar=False)
sp_bge = model_bge.encode(sem_docs, normalize_embeddings=True, show_progress_bar=False)
sq_bge = model_bge.encode(["Represent this sentence for searching relevant passages: " + q for q in sq_texts], normalize_embeddings=True, show_progress_bar=False)
bm25_sem = BM25Okapi([tokens_norm(d) for d in sem_docs])

sem_res = {s: {"top1": 0, "hit3": 0} for s in ["memless_palace_v2", "repo_hash256_vector", "bm25_okapi", "real_minilm_l6_v2", "real_bge_small_v15"]}
for idx, (gold_id, q) in enumerate(sem_queries):
    p_ids = palace_v2_query(sem_docs, q, k=5, enable_spreading=True)
    qv_h = embed256_hash(q)
    dv_h = np.stack([embed256_hash(d) for d in sem_docs])
    h_ids = np.argsort(-(dv_h @ qv_h)).tolist()
    bm_ids = np.argsort(-bm25_sem.get_scores(tokens_norm(q))).tolist()
    m_ids = np.argsort(-(sp_minilm @ sq_minilm[idx])).tolist()
    b_ids = np.argsort(-(sp_bge @ sq_bge[idx])).tolist()

    for name, ranked in [
        ("memless_palace_v2", p_ids),
        ("repo_hash256_vector", h_ids),
        ("bm25_okapi", bm_ids),
        ("real_minilm_l6_v2", m_ids),
        ("real_bge_small_v15", b_ids),
    ]:
        if ranked and ranked[0] == gold_id:
            sem_res[name]["top1"] += 1
        if gold_id in ranked[:3]:
            sem_res[name]["hit3"] += 1

for s, m in sem_res.items():
    print(f"  {s:22s}: Top-1={m['top1']:2d}/25 ({100*m['top1']/25:5.1f}%) | Hit@3={m['hit3']:2d}/25 ({100*m['hit3']/25:5.1f}%)")
results["semantic_paraphrase_25"] = sem_res

# ==============================================================================
# 7. Exact Key Lookup Speed Sanity Check (1M records: Python dict vs FAISS FlatIP vs FAISS HNSW)
# ==============================================================================
print("\n=== BENCHMARK 1 SPEED SANITY CHECK: 1M Exact Keys & FAISS HNSW vs FlatIP ===")
# Python dict 1M exact key lookup
keys_1m = {f"U+{0x4E00 + i:04X} kDefinition": f"record_{i}" for i in range(1_000_000)}
sample_keys = [f"U+{0x4E00 + ((j * 7919 + 12345) % 1_000_000):04X} kDefinition" for j in range(212)]
dict_ns = []
dict_hits = 0
for j, k in enumerate(sample_keys):
    t = time.perf_counter_ns()
    val = keys_1m.get(k)
    dt = time.perf_counter_ns() - t
    if j >= 12:
        dict_ns.append(dt)
        if val is not None:
            dict_hits += 1
dict_ns.sort()
dict_p50_us = round(dict_ns[len(dict_ns)//2] / 1000.0, 3)
print(f"  Python dict (1M exact keys): p50={dict_p50_us} us, Top-1={dict_hits}/200 (100%)")

# FAISS HNSW vs FlatIP on 100k 384d vectors (fast latency comparison on 2-core CPU)
rng = np.random.default_rng(42)
mat100k = rng.standard_normal((100_000, 384), dtype=np.float32)
faiss.normalize_L2(mat100k)
q_mat = mat100k[:212].copy()

idx_flat = faiss.IndexFlatIP(384)
idx_flat.add(mat100k)
flat_ns = []
for j in range(212):
    t = time.perf_counter_ns()
    idx_flat.search(q_mat[j:j+1], 5)
    dt = time.perf_counter_ns() - t
    if j >= 12:
        flat_ns.append(dt)
flat_ns.sort()

idx_hnsw = faiss.IndexHNSWFlat(384, 32, faiss.METRIC_INNER_PRODUCT)
idx_hnsw.hnsw.efSearch = 64
idx_hnsw.add(mat100k)
hnsw_ns = []
for j in range(212):
    t = time.perf_counter_ns()
    idx_hnsw.search(q_mat[j:j+1], 5)
    dt = time.perf_counter_ns() - t
    if j >= 12:
        hnsw_ns.append(dt)
hnsw_ns.sort()

flat_p50_us = round(flat_ns[len(flat_ns)//2] / 1000.0, 1)
hnsw_p50_us = round(hnsw_ns[len(hnsw_ns)//2] / 1000.0, 1)
print(f"  FAISS FlatIP (100k 384d CPU): p50={flat_p50_us} us")
print(f"  FAISS HNSW32 (100k 384d CPU): p50={hnsw_p50_us} us ({flat_p50_us / max(hnsw_p50_us, 0.1):.1f}x faster than FlatIP)")

results["speed_sanity"] = {
    "python_dict_1m_p50_us": dict_p50_us,
    "faiss_flatip_100k_p50_us": flat_p50_us,
    "faiss_hnsw32_100k_p50_us": hnsw_p50_us,
}

Path("/working_dir/c_03c06a088bb6eacd/audit_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
print("\nDONE! Saved /working_dir/c_03c06a088bb6eacd/audit_results.json")
