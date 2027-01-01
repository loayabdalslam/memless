<p align="center">
  <a href="https://memless.racore.xyz/">
    <img src="assets/memless-logo.svg" width="118" height="118" alt="Memless — Blood-Powered Agentic Graph Database" />
  </a>
</p>

<h1 align="center">MEM<span style="color:#ff1739;">LESS</span></h1>

<p align="center">
  <strong>Fast, local-first lexical &amp; graph memory layer for AI agents — built natively in <a href="https://blood-lang.org/">Blood 0.0.29</a>.</strong><br/>
  Zero LLM indexing tax. Best paired in <strong>Hybrid RRF</strong> with a lightweight neural model like <code>BAAI/bge-small-en-v1.5</code>.
</p>

<p align="center">
  <a href="https://memless.racore.xyz/"><img src="https://img.shields.io/badge/LIVE-memless.racore.xyz-ff1739?style=for-the-badge&labelColor=090909" alt="Live Site" /></a>
  <a href="https://memless.racore.xyz/studio.html"><img src="https://img.shields.io/badge/STUDIO-Interactive_IDE-ed2344?style=for-the-badge&labelColor=090909" alt="Browser Studio" /></a>
  <a href="https://memless.racore.xyz/docs.html"><img src="https://img.shields.io/badge/DOCS-Full_Guide-ff4157?style=for-the-badge&labelColor=090909" alt="Docs" /></a>
  <img src="https://img.shields.io/badge/CORE-Blood_0.0.29-860322?style=for-the-badge&labelColor=090909" alt="Blood 0.0.29" />
  <img src="https://img.shields.io/badge/AUDIT-Fair_Apples_to_Apples-ff7c83?style=for-the-badge&labelColor=090909" alt="Fair Benchmark Audit" />
</p>

<p align="center">
  <a href="https://memless.racore.xyz/#reports"><strong>Fair Benchmark Reports</strong></a> ·
  <a href="blood/results/memless_benchmark_audit_report.md"><strong>Full Audit (AR)</strong></a> ·
  <a href="https://memless.racore.xyz/studio.html"><strong>Try Browser Studio</strong></a> ·
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#pricing--enterprise"><strong>Developer &amp; Enterprise</strong></a>
</p>

---

## Why Memless? (Honest &amp; Clear)

We ran a **strict, apples-to-apples benchmark audit** against real neural models (`BAAI/bge-small-en-v1.5`, `all-MiniLM-L6-v2`), standard `BM25Okapi`, `FAISS HNSW32`, `Python dict`, and same-schema `DuckDB` — and published the exact trade-offs:

- **Where Memless wins big:** As a **zero-LLM-cost lexical + graph memory layer** — and especially in **Hybrid RRF with `BAAI/bge-small-en-v1.5`**, where it achieves the **#1 overall score** on both **HotpotQA** (`91.50% R@5`, `52.00% Bridge@2`, `83.50% Bridge@5`) and **LongMemEval oracle** (`93.33% Hit@5`, `95.33% Hit@10`).
- **Standalone `Palace v2` (no neural model, no GPU):** Beats `BM25Okapi` and `all-MiniLM-L6-v2` on both HotpotQA (`90.50% R@5` vs `83.00%` / `78.75%`) and LongMemEval (`91.33% Hit@5` vs `84.67%` / `76.67%`).
- **Honest storage advantage:** With the exact same schema, **MCSR v1** is **`1.33×` smaller than DuckDB** for 2-column edges (`3.83` vs `5.11 B/edge`) and **`1.27×` smaller** for full 5-column timestamped+relation edges (`13.34` vs `16.95 B/edge`).
- **Where neural embeddings win (and why we recommend Hybrid):** On **paraphrased semantic questions** with zero exact word overlap (25 facts), real neural models score **`25/25 (100%)`** vs `Palace v2` **`7/25 (28%)`**. On exact-key lookup, a plain `Python dict` runs in `1.187 µs` vs Blood `memless_key` `2.5 µs` — so we no longer compare key lookups against brute-force `FAISS FlatIP`.

> **Legacy Rust core removed.** Everything runs natively on **Blood 0.0.29** under [`blood/`](blood/).  
> Audit environment: Intel Xeon 6985P-C (2 vCPU, 7.8 GiB RAM, Linux x86_64). Full data: [`memless_benchmark_audit_results.json`](blood/results/memless_benchmark_audit_results.json) · [`run_real_audit.py`](benchmarks/run_real_audit.py).

---

## Fair Benchmark Results (Apples-to-Apples)

### 01 · Multi-Hop Reasoning (`hotpotqa/hotpot_qa`, 200Q validation)
| System | Recall@2 | Recall@5 | Bridge Hit@2 | Bridge Hit@5 |
| :--- | ---: | ---: | ---: | ---: |
| **`Hybrid (Palace v2 + BGE-small RRF)`** | **`74.25%`** | **`91.50%`** | **`52.00%`** | **`83.50%`** |
| **Memless `Palace v2`** *(no neural model)* | `71.75%` | `90.50%` | `49.00%` | `82.00%` |
| `BAAI/bge-small-en-v1.5` (384d Neural) | `72.50%` | `87.00%` | `49.50%` | `74.50%` |
| `Hybrid (BM25 + BGE-small RRF)` | `70.25%` | `87.50%` | `45.50%` | `76.00%` |
| `BM25Okapi` (standard) | `63.75%` | `83.00%` | `35.50%` | `68.00%` |
| `all-MiniLM-L6-v2` (384d Neural) | `60.00%` | `78.75%` | `31.50%` | `60.00%` |
| Hash-256 baseline *(labeled "Vector" in old v0.4)* | `45.00%` | `68.75%` | `14.00%` | `42.50%` |

### 02 · Long Conversation Memory (`longmemeval_oracle`, 150Q / 4,564 turns)
| System | Hit@5 | Hit@10 | Turn Recall@5 | Turn Recall@10 |
| :--- | ---: | ---: | ---: | ---: |
| **`Hybrid (Palace v2 + BGE-small RRF)`** | **`93.33%`** | **`95.33%`** | **`72.00%`** | **`82.24%`** |
| **Memless `Palace v2`** *(no neural model)* | `91.33%` | `95.33%` | `70.49%` | `82.02%` |
| `Hybrid (BM25 + BGE-small RRF)` | `88.67%` | `94.67%` | `68.71%` | **`84.73%`** |
| `BAAI/bge-small-en-v1.5` (384d Neural) | `88.00%` | `95.33%` | `66.01%` | `84.28%` |
| `BM25Okapi` (standard) | `84.67%` | `93.33%` | `64.72%` | `78.81%` |
| Hash-256 baseline *(labeled "Vector" in old v0.4)* | `77.33%` | `91.33%` | `55.59%` | `71.37%` |
| `all-MiniLM-L6-v2` (384d Neural) | `76.67%` | `89.33%` | `47.76%` | `72.56%` |

> *Note:* Tested on `longmemeval_oracle.json` (~30.4 turns/question, so Top-10 covers ~1/3 of the conversation), not `longmemeval_s` (~500 turns).

### 03 · Semantic Paraphrase Test (25 facts, zero exact word overlap)
| System | Top-1 Exact | Hit@3 |
| :--- | ---: | ---: |
| **`BAAI/bge-small-en-v1.5`** (384d Neural) | **`25/25` (100.0%)** | **`25/25` (100.0%)** |
| **`all-MiniLM-L6-v2`** (384d Neural) | **`25/25` (100.0%)** | **`25/25` (100.0%)** |
| **Memless `Palace v2`** (lexical/graph) | `7/25` (28.0%) | `9/25` (36.0%) |
| Repo `embed256` hash | `6/25` (24.0%) | `7/25` (28.0%) |
| `BM25Okapi` (standard) | `5/25` (20.0%) | `11/25` (44.0%) |

### 04 · Fair Graph Compression (`KGraph/FB15k-237`, 310,116 triples)
| Format &amp; Columns Actually Stored | Size (Bytes) | Size (MB) | Bytes / Edge |
| :--- | ---: | ---: | ---: |
| **MCSR v1** *(2-col: no rel, `start=0, end=0`)* | **`1,186,222`** | **`1.13`** | **`3.83`** |
| DuckDB *(fair 2-col: `src INT32, tgt INT32`)* | `1,585,152` | `1.51` | `5.11` |
| MCSR v1 *(unix sec timestamps, no rel)* | `2,674,782` | `2.55` | `8.63` |
| MCSR v1 *(unix sec timestamps + `rel_id`)* | `3,020,100` | `2.88` | `9.74` |
| **MCSR v1** *(full: `rel_id` + unix µs timestamps)* | **`4,136,520`** | **`3.94`** | **`13.34`** |
| DuckDB *(5-col `BIGINT`, full schema)* | `5,255,168` | `5.01` | `16.95` |

### 05 · Exact Key Lookup (1M Unihan) &amp; ANN Clarification
| System / Task | p50 (µs) | Top-1 | Note |
| :--- | ---: | ---: | :--- |
| `Python dict` (1M exact key) | `1.187` | `200/200` (100%) | Hash lookup baseline |
| **Blood `memless_key`** (1M exact key) | `2.500` | `200/200` (100%) | Inverted index + binary search |
| `FAISS HNSW32` (100k × 384d CPU) | `957.1` | — | **25.3× faster** than brute-force `FlatIP` |
| `FAISS FlatIP` (100k × 384d CPU) | `24,213.6` | — | Exhaustive O(N) scan (not fair vs key lookup) |

### 06 · `LongMemEval-S` (~500 turns / ~115K tokens per Q) vs <img src="landing/assets/mem0.png" width="18" valign="middle" /> Mem0 &amp; <img src="landing/assets/zep.png" width="18" valign="middle" /> Zep

**A. Live `longmemeval_s_cleaned.json` — 120 stratified questions (20/category, ~5,800 sessions, `$0` LLM):**
| System | Session `R@5` | Session `R@10` | `Hit@5` | `Hit@10` |
| :--- | ---: | ---: | ---: | ---: |
| **Memless `Palace v2`** | **`88.12%`** | **`94.65%`** | **`94.17%`** | **`97.50%`** |
| `BM25Okapi` (standard) | `87.75%` | `92.43%` | `93.33%` | `95.83%` |

*(Per-category `R@5` for Palace v2: `single-session-user` **100%**, `single-session-assistant` **100%**, `knowledge-update` **95.0%**, `temporal-reasoning` **94.6%**, `single-session-preference` **70.0%**, `multi-session` **69.2%**.)*

**B. Live `longmemeval_s_cleaned.json` — 18 stratified questions (847 sessions) with real `all-MiniLM-L6-v2` + Hybrid RRF:**
| System | Session `R@5` | Session `R@10` | `Hit@5` | `Hit@10` |
| :--- | ---: | ---: | ---: | ---: |
| **`Hybrid (BM25 + MiniLM RRF)`** | **`93.06%`** | **`95.83%`** | **`100.00%`** | **`100.00%`** |
| **`Hybrid (Palace v2 + MiniLM RRF)`** | `87.50%` | **`95.83%`** | `94.44%` | **`100.00%`** |
| `BM25Okapi` | `87.50%` | `88.89%` | `94.44%` | `94.44%` |
| Memless `Palace v2` | `86.11%` | `86.11%` | `94.44%` | `94.44%` |
| `all-MiniLM-L6-v2` (384d Neural) | `81.94%` | `94.44%` | `83.33%` | `94.44%` |

**C. <img src="landing/assets/mem0.png" width="16" valign="middle" /> Mem0 &amp; <img src="landing/assets/zep.png" width="16" valign="middle" /> Zep (Graphiti) Reference Metrics on `LongMemEval-S`:**
| System | Metric (Source) | Retrieval Budget | Judge / Reader | Write-Time LLM Cost |
| :--- | :--- | :--- | :--- | :--- |
| <img src="landing/assets/zep.png" width="15" valign="middle" /> **Zep / Graphiti** *(paper, Jan 2025)* | `71.2%` E2E QA *(no raw R@5 published)* | ~50 graph items (~1.6K tok) | `GPT-4o` | High (LLM per session) |
| <img src="landing/assets/mem0.png" width="15" valign="middle" /> **Mem0 Platform** *(Apr 2026)* | `93.4%–94.4%` E2E QA (`90.4%` @ Top-50) | **Top-200** (~6.9K tok) | `GPT-5` | High (LLM extraction) |
| <img src="landing/assets/mem0.png" width="15" valign="middle" /> **Mem0** *(independent open R@5 / MemPalace)* | **`30%–45%` R@5** (`49.0%` QA) | **Top-5** (fair) | None / `GPT-4o` | High (LLM extraction) |

> **Zero LLM Indexing Tax:** Verified 100% true — `blood/facts.blood` extracts facts deterministically using 8 fixed separators (`" works at "`, `" uses "`, `" يعمل في "`, etc.) with zero LLM calls.  
> **16-Shard Throughput:** `3.36M ops/s` (`50,000` in-RAM link inserts in `14.86 ms`) — RAM-only microbenchmark, not durable disk writes.

---

## Quickstart

### 1. Native Blood Engine
```sh
git clone https://github.com/loayabdalslam/memless.git
cd memless/blood
blood check && blood test && blood build --release -o memless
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

### 3. Browser Studio, HTTP &amp; MCP
- Browser Studio (no install): **[memless.racore.xyz/studio.html](https://memless.racore.xyz/studio.html)**
- MCP stdio server: `./blood/memless agent.db mcp`
- Local HTTP API: `./blood/memless http 8787 agent.db`

---

## Pricing &amp; Enterprise

- **Developers, Students &amp; Open Source — Free &amp; Open:** Full local Blood engine, Python SDK, GraphDSL, Memory Palace v2, MCP server, and Browser Studio are free to use.
- **Enterprise &amp; Commercial Teams — Simple, Affordable Plan:** Commercial enterprise usage requires contacting us directly — our plan is lightweight and genuinely **low-cost** (no inflated enterprise tax).
  - **Official email:** [`hi@racore.xyz`](mailto:hi@racore.xyz?subject=Memless%20Enterprise%20Plan)

---

## Author

Built by **Loaii abdalslam** at **Racore.xyz Labs** · [memless.racore.xyz](https://memless.racore.xyz/) · [`hi@racore.xyz`](mailto:hi@racore.xyz) · MIT License (open developer use).
