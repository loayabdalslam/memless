# Memless · Blood preview

A local memory engine for agents. Built by Loaii Abdalslam at Racore.xyz Labs. This experimental branch has a native Blood engine and CLI, a stdio MCP server, a CGI adapter, and a static [landing page](landing/index.html).

## Build and test

Linux x86-64 with [Blood](https://blood-lang.org/) 0.0.29 and Clang 16+.

```sh
blood check
blood lint
blood test
blood build --release -o memless
sh smoke.sh ./memless
./memless bench
```

## Use

```sh
./memless notes.db remember 'Ada works on Atlas'
./memless notes.db ask 'Atlas'
./memless notes.db vector 'Ada works'
./memless notes.db link Ada Atlas
./memless notes.db link Atlas Cairo
./memless notes.db neighbors Ada
./memless notes.db path Ada Cairo
./memless notes.db fork draft.db
./memless draft.db unlink Atlas Cairo
./memless notes.db merge draft.db
./memless notes.db at 3 path Ada Cairo
./memless notes.db stats
```

Each remember, link or unlink advances the revision by one. Fork copies the journal to a new path. Merge accepts only a fast-forward. A failed lookup returns exit 1. Fields must be nonempty single lines without tabs. Files are plaintext. Each write validates and atomically replaces the whole journal. Use one writer. CLI reads replay the log.

The inverted index scores token overlap and favors newer entries on ties. It tries up to 16 recent candidates from the rarest known term, checks full matches with binary search, then counts overlaps if needed. Tokenization supports Arabic and English punctuation without stemming. Vector queries use normalized 64-dimensional signed token projections. These capture lexical similarity. Paths are directed breadth-first traversals.

## Interfaces

Run `./memless notes.db mcp` as a local stdio process. It holds the graph in memory. Give the process exclusive access and restart it after external changes. It supports initialize, ping, tools/list and tools/call. Tools ask, remember and neighbors accept text. Link, unlink and path take source and target. Use lowercase names. Messages are newline-delimited JSON up to 1 MiB.

The optional CGI handler accepts application/json POST requests on /ask, /vector, /remember, /link, /unlink, /neighbors, /path and /stats. Supply an array of string arguments. Configure the host with a fixed private file path, serialize requests and keep it local. There is no built-in authentication.

```sh
printf '["Atlas"]' | REQUEST_METHOD=POST CONTENT_TYPE=application/json PATH_INFO=/ask ./memless notes.db cgi
```

## Performance

See [methodology and all three runs](results/README.md). The common-term plus unique-ID workload took 0.311 µs at p50 versus 19.580 µs for exhaustive indexed BM25. The unique-ID case took 0.180 vs 0.190 µs. Both retrieved every expected record. These synthetic figures cover in-process retrieval only.

## Compatibility

This branch replaces the source tree for independent evaluation. Use [main](https://github.com/loayabdalslam/memless/tree/main) for the original Rust/Python implementation. Do not point this preview at existing databases. No migration or API parity is provided. Distributed replication, compressed CSR, quantized vector indexes, bitemporal conflict resolution, provenance, GraphDSL, Python SDK, FastAPI compatibility and the original dataset suites remain unported. The new tests cover the Blood implementation only.

MIT · see [LICENSE](LICENSE).
