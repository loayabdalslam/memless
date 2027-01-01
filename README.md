# Memless v0.5 — Blood Edition

**Native Blood 0.0.29 Agentic Graph Database** with GraphDSL, Memory Palace v2, BM25+, 256-bit `POPCNT` vectors, Hybrid RRF, Compressed Temporal CSR (`MCSR v1`), 16-Shard Partitioning, Replicated TCP Cluster, Python SDK, FastAPI REST, HTTP adapter, and MCP stdio server.

**The legacy Rust core has been removed.** Everything now runs natively on Blood 0.0.29 (`blood/`).

<p align="center">
  <a href="https://memless.racore.xyz/"><strong>Live Website (memless.racore.xyz)</strong></a> ·
  <a href="blood/README.md"><strong>Blood Engine Docs</strong></a> ·
  <a href="blood/results/README.md"><strong>Raw Benchmark Results</strong></a>
</p>

## What's New in v0.5 (Blood 0.0.29)

- **Full GraphDSL & NL Query Engine** (`blood/dsl.blood`): `traverse`, `aggregate`, `shortest_path`, `trace_provenance`, deterministic AR/EN NL-to-GraphDSL compiler, query router (`hybrid` / `dsl` / `multihop`), and iterative multi-hop planner.
- **Improved Retrieval Accuracy** (`blood/text.blood`, `blood/retrieval.blood`, `blood/palace.blood`): Arabic/English normalization, light stemming, consonant root skeletons, **BM25+** with exact coverage + phrase bonus, **inverted title index** for Memory Palace v2 spreading activation, **256-bit POPCNT** binary vectors, and **Hybrid RRF**.
- **Distributed Sharding & Replication** (`blood/sharding.blood`, `blood/cluster.blood`): In-process 16-shard FNV-1a partitioned graph (`3.36M ops/s`) + RF=2/3 consistent-hash TCP cluster.
- **Persistent Worker & Python SDK** (`blood/worker.blood`, `memless/storage/blood_store.py`): Zero-Rust Python SDK speaking NDJSON over stdio to the compiled native Blood binary. All `19/19` Blood unit tests and `16/16` pytest tests pass.

## Live Measured Benchmarks (Blood 0.0.29)

### 1. 1,000,000 Real Records (`Unicode Unihan 15.1.0`) vs Real Neural-Embedding RAG (`all-MiniLM-L6-v2` 384d CUDA + FAISS)

Corpus SHA-256: `170308ea6866f9762c31e193090e8d9c7ba5bb14139dc0ac48cd09636aa6f544` (200 timed queries after 12 warmups). Neural encoder ran on **NVIDIA GeForce RTX 3050 6GB CUDA** (`98.38 s`, `1,464.84 MB` float32 matrix). Blood indexed 1M rows in **`0.966 s`** on CPU.

| Workload | System | p50 (µs) | p95 (µs) | Top-1 Exact | Hit@5 |
|---|---|---:|---:|---:|---:|
| **Key lookup** | **Blood `memless_key`** | **`2.5`** | **`6.5`** | **`200/200` (100%)** | — |
| Key lookup | Blood `memless` (vs BM25/Cos64) | `6.3` | `11.7` | `200/200` (100%) | — |
| Key lookup | `binary_bm25` | `1,000.6` | `3,414.2` | `194/200` (97.0%) | — |
| Key lookup | `tfidf_key` | `555.9` | `1,465.2` | `42/200` (21.0%) | — |
| Key lookup | RAG: `FAISS FlatIP` (384d MiniLM) | `67,904.5` | `77,411.9` | `77/200` (38.5%) | `118/200` |
| Key lookup | RAG: `FAISS IVF-1024` (p=16) | `2,491.1` | `6,286.9` | `77/200` (38.5%) | `116/200` |
| Key lookup | RAG: `FAISS 1-Bit Binary` (384b) | `5,747.8` | `7,922.8` | `37/200` (18.5%) | `65/200` |
| **Gloss 3-word** | **Blood `memless_bm25plus_gloss`** | **`40.9`** | **`106.8`** | **`135/200` (67.5%)** | — |
| Gloss 3-word | `tfidf_gloss` | `18.7` | `53.2` | `125/200` (62.5%) | — |
| Gloss 3-word | Blood `memless_gloss` (overlap) | `0.9` | `2.4` | `122/200` (61.0%) | — |
| Gloss 3-word | RAG: `FAISS FlatIP` (384d MiniLM) | `71,806.5` | `88,844.2` | `64/200` (32.0%) | `100/200` |
| Gloss 3-word | RAG: `FAISS 1-Bit Binary` (384b) | `5,877.5` | `8,556.9` | `58/200` (29.0%) | `88/200` |
| Gloss 3-word | RAG: `FAISS IVF-1024` (p=16) | `1,527.3` | `3,159.1` | `32/200` (16.0%) | `45/200` |

### 2. Multi-Hop RAG, Agent Memory & Graph Compression (Native Blood 0.0.29)

| Dataset | Metric | Blood 0.0.29 Result | Notes |
|---|---|---|---|
| **KGraph/FB15k-237** (310,116 triples) | MCSR v1 disk size | **`1.13 MB` (`3.83 B/edge`)** | `89.9 ms` build (`3.45M e/s`), disk==RAM verified |
| **Unihan 1M** (1,000,000 edges) | MCSR v1 disk size | **`3.86 MB` (`3.86 B/edge`)** | `129.7 ms` build, disk==RAM verified |
| **16-Shard Blood Engine** | Sharded write throughput | **`3,364,941 ops/s`** | `50,000` tenant-isolated links in `14.86 ms` |
| **HotpotQA** (200Q worker IPC) | Recall@2 / Recall@5 | **`72.0%` / `90.5%`** | Bridge Hit@2: **`49.0%`**, Hit@5: **`82.0%`** (`0.5217 ms` p50) |
| **LongMemEval** (150Q / 4,564 turns) | Evidence Hit@5 / Hit@10 | **`91.33%` / `95.33%`** | Worker IPC p50 `1.0435 ms` |

Raw benchmark files:
- [`blood/results/neural_rag_1m.json`](blood/results/neural_rag_1m.json)
- [`blood/results/blood_hf_suite.json`](blood/results/blood_hf_suite.json)
- [`blood/results/win_sparse1.csv`](blood/results/win_sparse1.csv)
- [`blood/results/win_real1.csv`](blood/results/win_real1.csv)
- [`blood/results/win_shard.json`](blood/results/win_shard.json)
- [`blood/results/win_bench10k.csv`](blood/results/win_bench10k.csv)

## Quickstart

```sh
cd blood
blood check
blood test
blood build --release -o memless
```

```sh
# Python SDK (talks directly to the native Blood worker binary)
python -m pytest -v
python -m memless.cli demo
```

## Author & License

Built by **Loaii abdalslam** at **Racore.xyz Labs** · [memless.racore.xyz](https://memless.racore.xyz/) · MIT License.
