# Memless Blood 0.0.29 — Fair Benchmark Audit Results

**Audit date:** `2027-01-01`  
**Full audit report (Arabic):** [`memless_benchmark_audit_report.md`](memless_benchmark_audit_report.md)  
**Machine-readable results:** [`memless_benchmark_audit_results.json`](memless_benchmark_audit_results.json)  
**Reproducibility script:** [`../../benchmarks/run_real_audit.py`](../../benchmarks/run_real_audit.py)

## Key Fair Conclusions

All previous numerical outputs were **mathematically reproducible** (e.g. `91.33% / 95.33%` LongMemEval, `49.0% / 82.0%` HotpotQA, `1,186,222 bytes` = `3.83 B/edge` FB15k-237). However, the independent audit found **4 apples-to-oranges comparisons** in our earlier marketing framing, which we have now replaced everywhere:

1. **Unihan 1M Key Lookup (`27,162×` removed):** Comparing exact inverted-index key lookup (`U+4E00 kDefinition`) against brute-force O(N) `FAISS FlatIP` on hex codepoints was not a fair RAG comparison. On the same exact-key task, a plain `Python dict` runs in **`1.187 µs`**, while `FAISS HNSW32` (100k CPU) is **`25.3×` faster than `FlatIP`** (`957.1 µs` vs `24,213.6 µs`).
2. **Paraphrased Semantic Queries (25 agent-memory facts):** Real neural models (`all-MiniLM-L6-v2` and `BAAI/bge-small-en-v1.5`) score **`25/25 (100%)`**, while lexical `Memless Palace v2` scores **`7/25 (28.0%)` Top-1 / `9/25 (36.0%)` Hit@3**. Memless should be paired with a neural encoder for semantic paraphrase workloads.
3. **HotpotQA (200Q) & LongMemEval (150Q oracle) — Fair Real Baselines:** Earlier "Pure Vector RAG" baselines actually used `embed_local_rs` (a 256-dim FNV-1a hash, not a neural model). Replacing them with real `BAAI/bge-small-en-v1.5`, `all-MiniLM-L6-v2`, and `BM25Okapi` shows **Memless `Palace v2` + `BGE-small` (Hybrid RRF)** wins **#1 overall** on both benchmarks:
   - **HotpotQA (200Q):** `74.25% R@2`, `91.50% R@5`, `52.00% Bridge@2`, `83.50% Bridge@5`
   - **LongMemEval (150Q oracle, ~30.4 turns/Q):** `93.33% Hit@5`, `95.33% Hit@10`, `72.00% Turn R@5`
4. **FB15k-237 Compression (310,116 triples) — Fair Byte-for-Byte Comparison:** The `3.83 B/edge` (`1.13 MB`) figure omitted relation IDs and zeroed timestamps (`start=0, end=0`). Fair comparisons:
   - 2-col (`src, tgt`, no rel, zero timestamps): **MCSR v1 `3.83 B/edge` (`1.13 MB`)** vs **DuckDB `5.11 B/edge` (`1.51 MB`)** (`1.33×` smaller, not `7.07×`).
   - 5-col (`src, tgt, rel_id`, unix µs timestamps): **MCSR v1 `13.34 B/edge` (`3.94 MB`)** vs **DuckDB `16.95 B/edge` (`5.01 MB`)** (`1.27×` smaller).
5. **Zero LLM Indexing Tax:** Confirmed **100% technically true** — deterministic rule-based extraction (`blood/facts.blood`) with no LLM API call per write, trading off free-form phrasing outside its supported patterns.
6. **LongMemEval-S (`longmemeval_s_cleaned.json`, ~48 sessions / ~500 turns / ~115K tokens per Q) & Mem0 / Zep Comparison:**
   - **120 stratified questions (20/category, ~5,800 sessions, $0 LLM cost):** `Memless Palace v2` scores **`88.12%` R@5 · `94.65%` R@10 · `94.17%` Hit@5 · `97.50%` Hit@10** vs `BM25Okapi` `87.75%` R@5 · `92.43%` R@10.
   - **18 stratified questions (847 sessions) with real `all-MiniLM-L6-v2` + Hybrid RRF:** `Hybrid (BM25 + MiniLM RRF)` **`93.06%` R@5 · `100.0%` Hit@5/Hit@10**, `Hybrid (Palace v2 + MiniLM RRF)` `87.50%` R@5 · **`95.83%` R@10 · `100.0%` Hit@10**.
   - **Mem0 & Zep reference:** Zep/Graphiti paper (Jan 2025): `71.2%` E2E QA (`GPT-4o`, ~50 graph items / ~1.6K tok); Mem0 Platform (Apr 2026): `93.4%–94.4%` E2E QA (`GPT-5`, Top-200 / ~6.9K tok; `90.4%` @ Top-50); independent open `R@5` harness (MemPalace): Mem0 **`30%–45%` R@5** (`49.0%` QA w/ `GPT-4o`). Neither Mem0 nor Zep publishes raw `R@5`.

Raw files preserved for transparency: `win_sparse1.csv`, `win_real1.csv`, `win_shard.json`, `win_bench10k.csv`, `neural_rag_1m.json`, `blood_hf_suite.json`, `memless_benchmark_audit_report.md`, `memless_benchmark_audit_results.json`.
