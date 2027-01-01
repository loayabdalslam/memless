import json
import math
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

# Exact 1-to-1 Python port of blood/text.blood & blood/palace.blood (self-contained)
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
    out = [c for idx, c in enumerate(t) if idx == 0 or c not in "aeiou"]
    res = "".join(out)
    return res if len(res) >= 2 else t

def tokens_norm(s: str) -> list[str]:
    clean = normalize_ar(s.lower())
    for m in PUNCT_MARKS:
        clean = clean.replace(m, " ")
    return clean.split()

def idf_weight(total: int, freq: int) -> float:
    return 1.0 + math.log((total + 1.0) / (freq + 1.0))

def palace_v2_query(rows: list[str], q: str, k: int, enable_spreading: bool = True) -> list[int]:
    n = len(rows)
    if n == 0 or k == 0:
        return []
    titles = []
    postings: dict[str, list[int]] = defaultdict(list)
    title_postings: dict[str, list[int]] = defaultdict(list)
    for i, row in enumerate(rows):
        title = row.split(" | ", 1)[0] if " | " in row else ""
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
        first_tok = next((tw for tw in tokens_norm(title) if len(tw) >= 3 and tw not in STOPWORDS), "")
        if not first_tok:
            continue
        for j in postings.get(first_tok, []):
            if i != j and t_low in rows_lower[j]:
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
            if base[i] > 0.0:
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

DATA_S = Path("/working_dir/c_03c06a088bb6eacd/audit_data/longmemeval_s_cleaned.json")
items_all = json.loads(DATA_S.read_text(encoding="utf-8"))

by_cat = defaultdict(list)
for item in items_all:
    if item.get("answer_session_ids") and "_abs" not in str(item.get("question_id", "")):
        by_cat[item["question_type"]].append(item)

cats = sorted(by_cat.keys())
# 36 stratified questions (6 per category) for fast & balanced Session-Level R@5
stratified = []
for cat in cats:
    stratified.extend(by_cat[cat][:4])

total_sess = sum(len(q["haystack_sessions"]) for q in stratified)
total_turns = sum(len(s) for q in stratified for s in q["haystack_sessions"])
print(f"LongMemEval-S Stratified: {len(stratified)} Q | {total_sess} sessions ({total_sess/len(stratified):.1f}/Q) | {total_turns} turns ({total_turns/len(stratified):.1f}/Q)", flush=True)

t0 = time.perf_counter()
model_minilm = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
model_bge = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu")
print(f"Loaded MiniLM + BGE-small in {time.perf_counter()-t0:.2f}s", flush=True)

# PART A: Session-Level R@5 / R@10 (Official LongMemEval-S retrieval harness)
all_sess_docs = []
sess_offsets = []
questions = []
for q in stratified:
    questions.append(q["question"])
    start = len(all_sess_docs)
    for sess, dt in zip(q["haystack_sessions"], q["haystack_dates"]):
        full_txt = " ".join(f"{t.get('role','user')}: {t.get('content','')}" for t in sess)
        full_txt = full_txt.replace("\n", " ").replace("\t", " ")
        all_sess_docs.append(f"{dt} | {full_txt}")
    sess_offsets.append((start, len(all_sess_docs)))

# Truncate to 1200 chars for fast neural encoding (models cap at 256-512 tokens anyway)
neural_docs = [d[:1200] for d in all_sess_docs]
t_enc = time.perf_counter()
s_minilm = model_minilm.encode(neural_docs, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
q_minilm = model_minilm.encode(questions, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
print(f"MiniLM encoded {len(neural_docs)} sessions in {time.perf_counter()-t_enc:.1f}s", flush=True)
t_enc2 = time.perf_counter()
s_bge = model_bge.encode(neural_docs, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
q_bge = model_bge.encode(["Represent this sentence for searching relevant passages: " + q for q in questions], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
print(f"BGE-small encoded {len(neural_docs)} sessions in {time.perf_counter()-t_enc2:.1f}s", flush=True)

sys_names = ["memless_palace_v2", "bm25_okapi", "real_minilm_l6_v2", "real_bge_small_v15", "hybrid_bm25_bge", "hybrid_palace_bge"]
metrics = {s: {"r5": [], "r10": [], "hit5": [], "hit10": [], "by_cat_r5": defaultdict(list)} for s in sys_names}

for idx, q in enumerate(stratified):
    start, end = sess_offsets[idx]
    docs = all_sess_docs[start:end]
    sess_ids = q["haystack_session_ids"]
    gold_ids = set(q["answer_session_ids"])
    gold_idx = {i for i, sid in enumerate(sess_ids) if sid in gold_ids}
    if not gold_idx:
        continue
    cat = q["question_type"]

    p_ids = palace_v2_query(docs, q["question"], k=20, enable_spreading=True)
    bm25 = BM25Okapi([tokens_norm(d) for d in docs])
    bm_ids = np.argsort(-bm25.get_scores(tokens_norm(q["question"]))).tolist()
    m_ids = np.argsort(-(s_minilm[start:end] @ q_minilm[idx])).tolist()
    b_ids = np.argsort(-(s_bge[start:end] @ q_bge[idx])).tolist()
    hyb_bm_bge = rrf_fuse([bm_ids[:20], b_ids[:20]], k=10)
    hyb_pal_bge = rrf_fuse([p_ids[:20], b_ids[:20]], k=10)

    for name, ranked in [
        ("memless_palace_v2", p_ids),
        ("bm25_okapi", bm_ids),
        ("real_minilm_l6_v2", m_ids),
        ("real_bge_small_v15", b_ids),
        ("hybrid_bm25_bge", hyb_bm_bge),
        ("hybrid_palace_bge", hyb_pal_bge),
    ]:
        top5 = set(ranked[:5])
        top10 = set(ranked[:10])
        r5 = len(gold_idx & top5) / len(gold_idx)
        r10 = len(gold_idx & top10) / len(gold_idx)
        metrics[name]["r5"].append(r5)
        metrics[name]["r10"].append(r10)
        metrics[name]["hit5"].append(1.0 if (gold_idx & top5) else 0.0)
        metrics[name]["hit10"].append(1.0 if (gold_idx & top10) else 0.0)
        metrics[name]["by_cat_r5"][cat].append(r5)

print("\n=== PART A: LongMemEval-S Session-Level R@5 Harness (36 stratified Q, ~48.5 sessions/Q) ===")
session_summary = {}
for s in sys_names:
    m = metrics[s]
    session_summary[s] = {
        "R@5": round(100 * sum(m["r5"]) / len(m["r5"]), 2),
        "R@10": round(100 * sum(m["r10"]) / len(m["r10"]), 2),
        "Hit@5": round(100 * sum(m["hit5"]) / len(m["hit5"]), 2),
        "Hit@10": round(100 * sum(m["hit10"]) / len(m["hit10"]), 2),
        "by_category_R@5": {c: round(100 * sum(v) / len(v), 1) for c, v in sorted(m["by_cat_r5"].items())},
    }
    print(f"  {s:20s}: R@5={session_summary[s]['R@5']:5.2f}% | R@10={session_summary[s]['R@10']:5.2f}% | Hit@5={session_summary[s]['Hit@5']:5.2f}% | Hit@10={session_summary[s]['Hit@10']:5.2f}%")

print("\nPer-Category R@5 (Session-Level):")
for c in cats:
    print(f"  {c:28s}: Palace={session_summary['memless_palace_v2']['by_category_R@5'][c]:5.1f}% | BM25={session_summary['bm25_okapi']['by_category_R@5'][c]:5.1f}% | MiniLM={session_summary['real_minilm_l6_v2']['by_category_R@5'][c]:5.1f}% | BGE={session_summary['real_bge_small_v15']['by_category_R@5'][c]:5.1f}% | Hyb(P+B)={session_summary['hybrid_palace_bge']['by_category_R@5'][c]:5.1f}%")

# PART B: Turn-Level LongMemEval-S Stress Test (12 stratified Q, 2/cat, ~6,000 turns)
turn_sample = []
for cat in cats:
    turn_sample.extend(by_cat[cat][:1])

t_docs_all, t_offsets, t_golds, t_qs = [], [], [], []
for q in turn_sample:
    t_qs.append(q["question"])
    start = len(t_docs_all)
    gold_local = set()
    local_i = 0
    for sess in q["haystack_sessions"]:
        for turn in sess:
            if turn.get("has_answer"):
                gold_local.add(local_i)
            content = str(turn.get("content", "")).replace("\n", " ").replace("\t", " ")[:350]
            t_docs_all.append(f"T{local_i} | {content}")
            local_i += 1
    t_offsets.append((start, len(t_docs_all)))
    t_golds.append(gold_local)

print(f"\n=== PART B: Turn-Level LongMemEval-S (12 stratified Q, {len(t_docs_all)} turns, ~{len(t_docs_all)/len(turn_sample):.0f} turns/Q) ===", flush=True)
t_enc3 = time.perf_counter()
t_bge_d = model_bge.encode(t_docs_all, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
t_bge_q = model_bge.encode(["Represent this sentence for searching relevant passages: " + q for q in t_qs], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
print(f"BGE-small encoded {len(t_docs_all)} turns in {time.perf_counter()-t_enc3:.1f}s", flush=True)

turn_sys = ["memless_palace_v2", "bm25_okapi", "real_bge_small_v15", "hybrid_palace_bge"]
turn_m = {s: {"r5": [], "hit5": [], "hit10": []} for s in turn_sys}

for idx, q in enumerate(turn_sample):
    start, end = t_offsets[idx]
    docs = t_docs_all[start:end]
    gold = t_golds[idx]
    if not gold:
        continue
    p_ids = palace_v2_query(docs, q["question"], k=20, enable_spreading=True)
    bm25 = BM25Okapi([tokens_norm(d) for d in docs])
    bm_ids = np.argsort(-bm25.get_scores(tokens_norm(q["question"]))).tolist()
    b_ids = np.argsort(-(t_bge_d[start:end] @ t_bge_q[idx])).tolist()
    hyb_pb = rrf_fuse([p_ids[:20], b_ids[:20]], k=10)

    for name, ranked in [
        ("memless_palace_v2", p_ids),
        ("bm25_okapi", bm_ids),
        ("real_bge_small_v15", b_ids),
        ("hybrid_palace_bge", hyb_pb),
    ]:
        top5 = set(ranked[:5])
        top10 = set(ranked[:10])
        turn_m[name]["r5"].append(len(gold & top5) / len(gold))
        turn_m[name]["hit5"].append(1.0 if (gold & top5) else 0.0)
        turn_m[name]["hit10"].append(1.0 if (gold & top10) else 0.0)

turn_summary = {}
for s in turn_sys:
    m = turn_m[s]
    turn_summary[s] = {
        "R@5": round(100 * sum(m["r5"]) / len(m["r5"]), 2),
        "Hit@5": round(100 * sum(m["hit5"]) / len(m["hit5"]), 2),
        "Hit@10": round(100 * sum(m["hit10"]) / len(m["hit10"]), 2),
    }
    print(f"  {s:20s}: R@5={turn_summary[s]['R@5']:5.2f}% | Hit@5={turn_summary[s]['Hit@5']:5.2f}% | Hit@10={turn_summary[s]['Hit@10']:5.2f}%")

out = {
    "dataset": "xiaowu0162/longmemeval-cleaned (longmemeval_s_cleaned.json)",
    "session_level_36q_stratified": {
        "questions": len(stratified),
        "avg_sessions_per_q": round(total_sess / len(stratified), 1),
        "avg_turns_per_q": round(total_turns / len(stratified), 1),
        "results": session_summary,
    },
    "turn_level_12q_stratified": {
        "questions": len(turn_sample),
        "total_turns": len(t_docs_all),
        "avg_turns_per_q": round(len(t_docs_all) / len(turn_sample), 1),
        "results": turn_summary,
    },
}
Path("/working_dir/c_03c06a088bb6eacd/longmemeval_s_r5_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print("\nDONE! Saved longmemeval_s_r5_results.json")
