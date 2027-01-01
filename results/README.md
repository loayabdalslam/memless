# Retrieval benchmark

Run `./memless bench` three times after a release build. See [source](../bench.blood). Each run emits nearest-rank p50, p95 and p99 in nanoseconds plus a final comment recording cosine hits. The site reports the median of the three per-run percentiles in microseconds.

Linux x86-64, AMD EPYC 9V74, Blood 0.0.29, Clang 19 via Zig cc with GCC linking. One process per run. Host contention was uncontrolled. Inspect the p99 variance in [run 1](run1.csv), [run 2](run2.csv) and [run 3](run3.csv).

Each of 10,000 records contains a unique agent ID, the common word assigned and a unique project ID. Two directed links lead from each agent via its project to a team. Timed inserts exclude graph links. Each read workload skips 100 warmups then measures 5,000 deterministic queries using a coprime stride. Lexical runs rotate and reverse execution order. Each timer includes tokenization and result copying. Path timing includes path formatting.

| Query | p50 µs | p95 µs | Top-1 hits |
|---|---:|---:|---:|
| Memless ID | 0.180 | 1.362 | 5000 |
| BM25 ID | 0.190 | 1.332 | 5000 |
| Memless common + ID | 0.311 | 1.442 | 5000 |
| BM25 common + ID | 19.580 | 34.031 | 5000 |
| Cosine common + ID | 379.385 | 2028.665 | 4996 |

The BM25 reference shares the same postings and reuses score buffers. With equal lengths and one occurrence per term, the BM25 term-frequency factor is one. It visits all postings without dynamic pruning. The mixed workload favors intersection because one term matches the entire corpus. Optimized BM25 implementations may skip those postings. The separate exact cosine scan uses 64 signed hash features per row, includes query embedding and excludes matrix construction. No learned embeddings, ANN, reranking, disk I/O, RPC or generation are measured. No conclusions about end-to-end RAG or natural language QA follow from this benchmark.
