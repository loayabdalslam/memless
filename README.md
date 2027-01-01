<p align="center">
  <a href="https://memless.racore.xyz/">
    <img src="assets/memless-logo.svg" width="118" height="118" alt="Memless — Blood-Powered Agentic Graph Database" />
  </a>
</p>

<h1 align="center">MEM<span style="color:#ff1739;">LESS</span></h1>

<p align="center">
  <strong>Stupidly fast, local-first memory for AI agents — rebuilt natively in <a href="https://blood-lang.org/">Blood 0.0.29</a>.</strong><br/>
  No garbage collector. No Rust toolchain. Zero LLM indexing tax.
</p>

<p align="center">
  <a href="https://memless.racore.xyz/"><img src="https://img.shields.io/badge/LIVE-memless.racore.xyz-ff1739?style=for-the-badge&labelColor=090909" alt="Live Site" /></a>
  <a href="https://memless.racore.xyz/studio.html"><img src="https://img.shields.io/badge/STUDIO-Interactive_IDE-ed2344?style=for-the-badge&labelColor=090909" alt="Browser Studio" /></a>
  <a href="https://memless.racore.xyz/docs.html"><img src="https://img.shields.io/badge/DOCS-Full_Guide-ff4157?style=for-the-badge&labelColor=090909" alt="Docs" /></a>
  <img src="https://img.shields.io/badge/CORE-Blood_0.0.29-860322?style=for-the-badge&labelColor=090909" alt="Blood 0.0.29" />
  <img src="https://img.shields.io/badge/PYTHON-3.11+-ff7c83?style=for-the-badge&labelColor=090909" alt="Python 3.11+" />
</p>

<p align="center">
  <a href="https://memless.racore.xyz/#reports"><strong>5 Benchmark Reports</strong></a> ·
  <a href="https://memless.racore.xyz/studio.html"><strong>Try Browser Studio</strong></a> ·
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#pricing--enterprise"><strong>Developer &amp; Enterprise</strong></a>
</p>

---

## Why Memless? (in plain English)

AI agents forget things fast. Most apps bolt on a heavy Vector RAG database or pay an LLM API call on every message just to remember basic facts.

**Memless** replaces that stack with **one tiny native Blood binary** that:

- ⚡ **Finds 1 exact record out of 1,000,000 in `2.5 µs`** (`200/200` exact) — **27,162× faster** than exact 384-dim Neural RAG (`MiniLM + FAISS FlatIP`).
- 🧠 **Connects two clues (multi-hop)** using **Memory Palace v2** (`49.0%` Bridge Hit@2 vs `12.8%` Vector RAG — **3.83× better**).
- 💬 **Remembers facts across thousands of chat turns** (`95.33%` LongMemEval Hit@10, `91.33%` Hit@5) at **$0 LLM indexing cost**.
- 🗜️ **Packs 310,116 Freebase graph edges into `1.13 MB` (`3.83 bytes/edge`)** — **2.11× smaller than old Rust** and **7.07× smaller than DuckDB**.
- 🌍 **Speaks Arabic & English natively** with normalization, light stemming, and consonant root skeletons.
- 🕰️ **Supports Time-Travel & Git-like Branching** (`as_of`, `fork`, `merge`, `discard`) so facts evolve without erasing history.

> **The legacy Rust core has been removed.** Everything now runs natively on **Blood 0.0.29** under [`blood/`](blood/).

---

## At-a-Glance Scorecard (Who Memless Beats)

All numbers below are **live-measured** on real datasets — no mock data, no hand-picked competitor quotes. Full interactive visual reports are live at **[memless.racore.xyz/#reports](https://memless.racore.xyz/#reports)**.

| Competitor / Baseline | Test | Winner | Real Advantage |
| :--- | :--- | :---: | :--- |
| **Neural RAG (`all-MiniLM-L6-v2` + `FAISS FlatIP`)** | 1M Keys & 3-Word Gloss | **Memless Blood** | **27,162× faster** keys · **100% vs 38.5%** · **135 vs 64** gloss · **101.8× faster** index |
| **Neural RAG (`MiniLM + FAISS IVF-1024`)** | 1M Keys & 3-Word Gloss | **Memless Blood** | **996× faster** keys · **4.2× more** exact gloss hits (135 vs 32) |
| **Pure Vector RAG (Baseline)** | HotpotQA & LongMemEval | **Memless Blood** | **3.83× more** Bridge@2 · **+26.5 pts** R@5 · **+8.6 pts** LongMem Hit@5 |
| **TF-IDF (Sparse Cosine)** | 1M Keys & 3-Word Gloss | **Memless Blood** | **222× faster** keys (200 vs 42) · **+10 more** exact gloss hits (135 vs 125) |
| **Binary BM25** | 1M Key Lookup | **Memless Blood** | **158.8× faster** (`6.3 µs` vs `1,000.6 µs`) · 200 vs 194 exact |
| **Old Rust Engine (Memless v0.4)** | HotpotQA / LongMem / FB15k | **Memless Blood** | **+13.6 pts** HotpotQA R@2 · **+4.5 pts** LongMem Hit@5 · **2.11× smaller** disk |
| **DuckDB (On-Disk SQL)** | FB15k-237 (310k triples) | **Memless Blood** | **7.07× smaller** on disk (`1.13 MB` vs `8.01 MB`) |

---

## The 5 Standalone Benchmark Reports

### 01 · Exact Key Lookup on 1,000,000 Real Records (`Unihan 15.1.0`)
| System | p50 (µs) | p95 (µs) | Top-1 Exact | Hit@5 / Build |
| :--- | ---: | ---: | ---: | :--- |
| **Blood `memless_key`** | **`2.5`** | **`6.5`** | **`200/200` (100%)** | `0.966 s` CPU ingest |
| Blood `memless` (vs BM25/Cos64) | `6.3` | `11.7` | `200/200` (100%) | Shared postings |
| `binary_bm25` | `1,000.6` | `3,414.2` | `194/200` (97.0%) | Inverted index |
| `tfidf_key` | `555.9` | `1,465.2` | `42/200` (21.0%) | Sparse cosine |
| RAG: `FAISS FlatIP` (384d MiniLM) | `67,904.5` | `77,411.9` | `77/200` (38.5%) | `118/200` · `1.46 GB` |
| RAG: `FAISS IVF-1024` (p=16) | `2,491.1` | `6,286.9` | `77/200` (38.5%) | `116/200` · `5.72 s` train |
| RAG: `FAISS 1-Bit Binary` (384b) | `5,747.8` | `7,922.8` | `37/200` (18.5%) | `65/200` · `45.8 MB` |

### 02 · Messy 3-Word Definition Search on 1,000,000 Records
| System | p50 (µs) | p95 (µs) | Top-1 Exact | Hit@5 |
| :--- | ---: | ---: | ---: | ---: |
| **Blood `bm25_plus` (New)** | **`40.9`** | **`106.8`** | **`135/200` (67.5%)** | — |
| `tfidf_gloss` | `18.7` | `53.2` | `125/200` (62.5%) | — |
| Blood `memless_gloss` (overlap) | `0.9` | `2.4` | `122/200` (61.0%) | — |
| RAG: `FAISS FlatIP` (384d MiniLM) | `71,806.5` | `88,844.2` | `64/200` (32.0%) | `100/200` |
| RAG: `FAISS 1-Bit Binary` (384b) | `5,877.5` | `8,556.9` | `58/200` (29.0%) | `88/200` |
| RAG: `FAISS IVF-1024` (p=16) | `1,527.3` | `3,159.1` | `32/200` (16.0%) | `45/200` |

### 03 · Multi-Hop Reasoning (`hotpotqa/hotpot_qa`, 200Q Live Worker)
| System | Recall@2 | Recall@5 | Bridge Hit@2 | Bridge Hit@5 | p50 ms |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Blood 0.0.29 Palace v2** | **`72.0%`** | **`90.5%`** | **`49.0%`** | **`82.0%`** | `0.5217` *(IPC)* |
| Old Rust v0.4 (1,000Q) | `58.4%` | `91.3%` | `34.8%` | `83.8%` | `0.0169` |
| Pure Vector RAG (1,000Q) | `41.2%` | `64.0%` | `12.8%` | `39.5%` | `0.0490` |

### 04 · Long Conversation Memory (`xiaowu0162/longmemeval`, 150Q / 4,564 turns)
| System | Hit@5 | Hit@10 | p50 ms | p95 ms |
| :--- | ---: | ---: | ---: | ---: |
| **Blood 0.0.29 Palace v2** | **`91.33%`** | **`95.33%`** | `1.0435` *(IPC)* | `1.8657` *(IPC)* |
| Old Rust v0.4 (479Q) | `86.8%` | `93.5%` | `0.0197` | `0.0303` |
| Pure Vector RAG (479Q) | `82.7%` | `93.3%` | `0.1018` | `0.2014` |

### 05 · Storage Compression & 16-Shard Scale
- **FB15k-237 (310,116 triples) — MCSR v1:** **`1.13 MB` (`3.83 B/edge`)**, built in **`89.9 ms` (`3.45M e/s`)**, verified `Disk == RAM`.
- **Unihan 1M (1,000,000 edges) — MCSR v1:** **`3.86 MB` (`3.86 B/edge`)**, built in **`129.7 ms`**.
- **16-Shard Blood Engine:** **`3,364,941 ops/sec`** (`50,000` tenant-isolated links in `14.86 ms`).

> **Honest methodology notes:** Unihan corpus SHA-256 `170308ea6866f9762c31e193090e8d9c7ba5bb14139dc0ac48cd09636aa6f544` (200 timed queries after 12 warmups). Neural RAG used general-purpose `sentence-transformers/all-MiniLM-L6-v2` (FP16 on RTX 3050 CUDA, `98.38 s`, `1,464.84 MB` float32 matrix). Worker IPC timings include JSON stdio round-trip overhead. MCSR v1 excludes string relation labels.
> Raw data: [`neural_rag_1m.json`](blood/results/neural_rag_1m.json) · [`blood_hf_suite.json`](blood/results/blood_hf_suite.json) · [`win_sparse1.csv`](blood/results/win_sparse1.csv) · [`win_real1.csv`](blood/results/win_real1.csv) · [`win_shard.json`](blood/results/win_shard.json)

---

## Quickstart

### 1. Native Blood Engine
```sh
git clone https://github.com/loayabdalslam/memless.git
cd memless/blood
blood check
blood test                        # 19/19 passing
blood build --release -o memless
./memless demo.db remember "OrderService switched from Redis to Dragonfly."
./memless demo.db route "What changed for OrderService and why?"
```

### 2. Python SDK (talks directly to the native Blood worker)
```python
from memless import MemlessDB

with MemlessDB(":memory:") as db:
    print(db.backend)  # -> "blood"
    db.remember("OrderService uses Redis for caching.")
    db.remember("OrderService switched from Redis to Dragonfly because of memory overhead.")
    print(db.ask("What cache does OrderService use?").answer)
```

### 3. Browser Studio & MCP Server
- Try it right in your browser (no install): **[memless.racore.xyz/studio.html](https://memless.racore.xyz/studio.html)**
- Run MCP stdio server: `./blood/memless agent.db mcp`
- Run local HTTP API: `./blood/memless http 8787 agent.db`

---

## What’s Inside `blood/`

| Module | What it does |
| :--- | :--- |
| [`blood/dsl.blood`](blood/dsl.blood) | Full GraphDSL (`traverse`, `aggregate`, `shortest_path`, `trace_provenance`), AR/EN NL compiler, router & multi-hop planner |
| [`blood/text.blood`](blood/text.blood) | Arabic & English normalization, light stemming, consonant root skeletons, 256-dim n-gram hash vectors |
| [`blood/palace.blood`](blood/palace.blood) | Memory Palace v2 with inverted title index and spreading activation |
| [`blood/retrieval.blood`](blood/retrieval.blood) | BM25+ with coverage & phrase bonus + Hybrid Reciprocal Rank Fusion (RRF) |
| [`blood/quant.blood`](blood/quant.blood) | 64-bit / 256-bit `POPCNT` binary vectors + `int8` quantization |
| [`blood/csr.blood`](blood/csr.blood) | Delta + varint compressed temporal CSR (`MCSR v1`, `3.83 B/edge`) |
| [`blood/sharding.blood`](blood/sharding.blood) | 16-shard FNV-1a partitioned graph (`3.36M ops/s`) |
| [`blood/cluster.blood`](blood/cluster.blood) | Consistent-hash ring RF=2/3 replicated TCP cluster |
| [`blood/worker.blood`](blood/worker.blood) | Persistent NDJSON stdio worker powering the Python SDK |

---

## Pricing & Enterprise

- **Developers, Students & Open Source — Free & Open:** Full local Blood engine, Python SDK, GraphDSL, Memory Palace v2, MCP server, and Browser Studio are free to use.
- **Enterprise & Commercial Teams — Simple, Affordable Plan:** If you want to deploy Memless inside a company or commercial product, please reach out — our enterprise plan is lightweight and genuinely **low-cost** (no inflated enterprise tax).
  - **Official email:** [`hi@racore.xyz`](mailto:hi@racore.xyz?subject=Memless%20Enterprise%20Plan)

---

## Author

Built by **Loaii abdalslam** at **Racore.xyz Labs** · [memless.racore.xyz](https://memless.racore.xyz/) · [`hi@racore.xyz`](mailto:hi@racore.xyz) · MIT License (open developer use).
