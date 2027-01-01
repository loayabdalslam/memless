# Unihan retrieval and graph measurements

The [Unicode Unihan database](https://www.unicode.org/reports/tr38/) contains code point, property and value triples. We used the eight Unihan files in Debian unicode-data 15.1.0. The selection is the first million unique full lines sorted bytewise. This favors certain code point ranges. There are 85,790 distinct code points and no duplicate code point/property pairs. The corpus is not distributed here.

## Reproduce

Build the executable as shown in the [package guide](../README.md). Supply a directory containing Unihan_*.txt.bz2 version 15.1.0. From the Blood package directory run

```sh
sh corpus.sh /usr/share/unicode > unihan.tsv
sha256sum unihan.tsv
for i in 1 2 3; do
  ./engine million unihan.tsv > real$i.csv
  ./engine sparse unihan.tsv > sparse$i.csv
done
sh csr-test.sh ./engine unihan.tsv
```

Expected SHA-256 is `170308ea6866f9762c31e193090e8d9c7ba5bb14139dc0ac48cd09636aa6f544` for 27,527,465 bytes. Three separate processes per suite on Linux x86-64, AMD EPYC 9V74, Blood 0.0.29 release, Clang 19 via Zig cc and GCC linking. No CPU pinning. Each run repeats the same 200 timed queries after 12 warmups. Raw timings are nanoseconds with comment lines for hits. Values below are medians of three nearest-rank percentiles, in microseconds. Host scheduling affected tail latency.

| Retrieval | p50 µs | p95 µs | p99 µs | Exact top 1 |
|---|---:|---:|---:|---:|
| memless | 10.876 | 77.698 | 586.128 | 200/200 |
| binary_bm25 | 1677.793 | 5545.115 | 8979.842 | 194/200 |
| cosine64 | 63873.553 | 108494.829 | 125957.605 | 160/200 |
| memless_key | 3.445 | 7.031 | 8.873 | 200/200 |
| tfidf_key | 543.463 | 2734.842 | 5131.786 | 42/200 |
| memless_gloss | 1.963 | 4.177 | 60.712 | 122/200 |
| tfidf_gloss | 12.399 | 53.030 | 435.886 | 125/200 |

## Interpretation

The real files measure key lookup. Inputs contain only code point and property. The target is the exact row. The [harness](../million.blood) rotates the order of overlap search, indexed binary-TF BM25 (k1 1.2, b 0.75) and exhaustive cosine on 64 signed token-hash features. The first two share postings. The vector matrix is precomputed. Document indexing and vector preparation are recorded separately.

The sparse files compare against pre-normalized binary TF-IDF cosine with an inverted index. The [second harness](../retrieval.blood) alternates methods. It repeats the key task and samples definitions with five or more tokens without U+ references, using words 1, 3 and 5. Other rows may also fit a definition fragment. The metric scores only exact source recovery. TF-IDF wins that task by three rows. The query set is deterministic and was reused while tuning. It is not a held-out semantic evaluation.

These are retrieval-stage baselines for RAG. None measures an end-to-end RAG pipeline, learned embedding service, ANN index or LLM answer quality. Do not extrapolate latency ratios to those systems.

[CSR checks](csr.txt) map each code point ordinal to all its source row ordinals. The 3,856,166 bytes include offsets, varint target deltas and time bounds, excluding all text and the label dictionary. RAM and disk agreed on seven sampled rows plus the small temporal fixture.

The run1–run3 CSVs are historical synthetic measurements from the earlier preview. Use the real and sparse files for this report.
