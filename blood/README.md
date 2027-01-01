# Memless in Blood

Native, local agent memory for Linux. The standalone Blood package needs no Rust or Python runtime. See [measurements](results/README.md) and [compatibility](#compatibility) before choosing a backend.

## Build and verify

Use Blood 0.0.29 and Clang 16+ on Linux x86-64. Run from this directory.

```sh
blood check
blood lint
blood test
blood build --release -o engine
sh smoke.sh ./engine
sh csr-test.sh ./engine
sh cluster-test.sh ./engine
sh http-test.sh ./engine
```

The integration tests use curl and loopback ports 18971–18973 and 18975. Use a private working directory. The database is a plaintext journal. A writer validates the journal and atomically replaces it. Use one process per file. CLI reads replay the journal. MCP caches an in-memory graph for its short-form tools. Restart after external changes.

## Memory and graph operations

```sh
./engine demo.db remember 'OrderService depends on AuthService.'
./engine demo.db remember 'AuthService uses Postgres.'
./engine demo.db ask 'What does AuthService use?'
./engine demo.db path OrderService Postgres
./engine demo.db link Postgres storage
./engine demo.db neighbors Postgres
./engine demo.db unlink Postgres storage
./engine demo.db at 3 neighbors Postgres
./engine demo.db fork draft.db
./engine draft.db remember 'An alternative plan'
./engine demo.db merge draft.db
./engine demo.db stats
./engine demo.db count
```

A journal event advances the revision by one. Fork creates an independent snapshot, merge accepts fast-forward histories only. A miss normally exits 1. Fields must be nonempty single lines without tabs. Natural language ingestion recognizes a limited set of English and Arabic relation phrases. Ordinary remember events are additive.

## Effective time, knowledge time and provenance

```sh
./engine team.db note red alice team 10 'Alice works at Acme.'
./engine team.db note red alice team 20 'Alice works at Nova.'
./engine team.db view red bob 2 15 ask Alice
./engine team.db view red bob 2 20 ask Alice
./engine team.db record run42 tool lookup sourceA
./engine team.db record run42 decision migrate sourceB
./engine team.db trace run42
./engine team.db ask 'How many tools were called?'
```

Note arguments are team, agent, visibility (private, team or global), effective time and text. View arguments are team, agent, maximum known revision, effective time and a query. Use nonnegative integers for both clocks. For recognized relations, the latest effective assignment visible for the subject and predicate wins. Equal times favor newer revisions. Global notes are visible without a context. Other notes require the view command. These are caller-supplied filters, not access control. Record connects a run to a step, tool or decision and then to its evidence. Trace traverses two hops.

## Retrieval

```sh
./engine demo.db remember 'Atlas | Maintained by Ada'
./engine demo.db remember 'Ada | Lives in Cairo'
./engine demo.db palace 2 Atlas
./engine demo.db vector Atlas
./engine demo.db binary 3 Atlas
./engine demo.db int8 3 Atlas
```

Ask ranks token overlap with recency tie-breaking. It checks up to 128 candidates from the shortest posting list using binary searches, falling back to full accumulation. Palace uses IDF and propagates scores to titles mentioned by matching documents. The 64-dimensional signed hash vectors support cosine, packed sign bits with POPCNT and int8 dot products. CLI vector indexes rebuild per invocation. The Blood functions allow reuse.

## Compressed CSR

```sh
printf '0 1 0 0\n1 2 0 0\n0 3 2 6\n' > graph.tsv
./engine csr build graph.tsv graph.mcsr
./engine csr disk graph.mcsr 0 3
./engine csr ram graph.mcsr 0 3
./engine csr bfs graph.mcsr 0 6 2
./engine csr path graph.mcsr 0 6 2
```

Each input row contains unsigned source, destination, inclusive start and exclusive end. Zero end means open. Source IDs must be below ten million. Destinations may be leaves. Assign dense IDs to limit offset-table size. Query arguments are source and time followed by depth for bfs or target for path. The little-endian MCSR v1 file has an eight-byte signature, row count, absolute u64 offsets and varint triples of destination delta, start and end. Disk queries read the header, two offsets and one row. Use trusted files.

## Replicated TCP graph

Run each node in its own shell, with its own journal.

```sh
./engine node 9010 a.db
./engine node 9011 b.db
./engine node 9012 c.db
```

```sh
./engine cluster 9010,9011,9012 2 link agent7 10 42
./engine cluster 9010,9011,9012 2 neighbors agent7 10
./engine cluster 9010,9011,9012 2 unlink agent7 10 42
```

A consistent hash ring assigns 128 virtual nodes per port. Agent keys select distinct replicas. All configured replicas must acknowledge a write for success. A failed operation may have updated some replicas. Reads use the first responsive replica and may be stale. Keep membership fixed. There is no consensus, automatic repair or rebalancing. Servers accept one local connection at a time, without authentication or idle timeouts. Do not expose them externally.

## Interfaces

- Run `./engine demo.db mcp` for newline-delimited JSON-RPC over stdio. Short tools ask, remember and neighbors use text. Path, link and unlink take source and target. The memless_ask and memless_remember aliases accept question and text respectively.
- Run `./engine http 8787 demo.db` for loopback HTTP. GET /health and POST /ask, /remember, /link, /unlink, /neighbors, /trace, /path and /stats accept application/json. Use question for ask, text for remember, source and optionally target for graph calls. Example below.
- The CGI command accepts JSON arrays of string arguments via stdin. See smoke.sh.

```sh
curl -H 'Content-Type: application/json' -d '{"question":"Who maintains Atlas?"}' http://127.0.0.1:8787/ask
```

## Compatibility

This native implementation has a separate file format and interface. Keep Rust data files separate. The original implementation is retained in the parent project. Native gaps include the Python extension and SDK, full GraphDSL and API schemas, managed branch lifecycle, original morphology and planner, external providers, cross-host networking, parallel shard workers and existing Rust file formats. Use the original implementation for those features. No claim of production or billion-scale parity is made.

Built by Loaii Abdalslam · Racore.xyz Labs · MIT
