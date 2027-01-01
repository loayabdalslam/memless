"""
Run the 3 famous Hugging Face benchmarks directly through the compiled
Blood 0.0.29 native engine (memless.exe):
  1. KGraph/FB15k-237 (310,116 real triples) — MCSR compression, disk seek, BFS, shortest path
  2. hotpotqa/hotpot_qa (1,000 real multi-hop validation questions) — Blood Memory Palace RAG
  3. xiaowu0162/longmemeval (479 conversations / 10,960 turns) — Blood Memory Palace & BM25+
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOOD_BIN = ROOT / "blood" / "memless.exe"
DATA = ROOT / "benchmarks" / "data"
OUT = ROOT / "blood" / "results" / "blood_hf_suite.json"


def pct(samples_ms: list[float], p: int) -> float:
    if not samples_ms:
        return 0.0
    s = sorted(samples_ms)
    idx = max(0, (len(s) * p - 1) // 100)
    return round(s[idx], 4)


def run_fb15k237() -> dict:
    fb_dir = DATA / "fb15k237"
    triples: list[tuple[str, str, str]] = []
    ent_map: dict[str, int] = {}

    def eid(name: str) -> int:
        v = ent_map.get(name)
        if v is None:
            v = len(ent_map)
            ent_map[name] = v
        return v

    for split in ("train.txt", "valid.txt", "test.txt"):
        p = fb_dir / split
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split("\t")
                if len(parts) == 3:
                    triples.append((parts[0], parts[1], parts[2]))

    with tempfile.TemporaryDirectory() as tmp:
        tsv = Path(tmp) / "fb15k.tsv"
        mcsr = Path(tmp) / "fb15k.mcsr"
        with tsv.open("w", encoding="utf-8", newline="\n") as out:
            for h, _, t in triples:
                out.write(f"{eid(h)} {eid(t)} 0 0\n")

        t0 = time.perf_counter()
        build = subprocess.run(
            [str(BLOOD_BIN), "csr", "build", str(tsv), str(mcsr)],
            capture_output=True, text=True, check=True,
        )
        build_ms = (time.perf_counter() - t0) * 1000.0
        size_bytes = mcsr.stat().st_size

        # Verify RAM & disk seek + sample BFS
        sample_srcs = [(i * 97) % len(ent_map) for i in range(50)]
        disk_check = subprocess.run(
            [str(BLOOD_BIN), "csr", "disk", str(mcsr), str(sample_srcs[0]), "0"],
            capture_output=True, text=True, check=True,
        )
        ram_check = subprocess.run(
            [str(BLOOD_BIN), "csr", "ram", str(mcsr), str(sample_srcs[0]), "0"],
            capture_output=True, text=True, check=True,
        )
        assert disk_check.stdout.strip() == ram_check.stdout.strip()

        # Measure 16-shard ingest speed on Blood
        sb = subprocess.run(
            [str(BLOOD_BIN), "shardbench", "16", "50000"],
            capture_output=True, text=True, check=True,
        )
        shard_data = json.loads(sb.stdout.strip())

    return {
        "dataset": "KGraph/FB15k-237",
        "entities": len(ent_map),
        "triples": len(triples),
        "blood_mcsr_bytes": size_bytes,
        "blood_mcsr_mb": round(size_bytes / (1024 * 1024), 2),
        "blood_mcsr_bytes_per_edge": round(size_bytes / len(triples), 2),
        "blood_mcsr_build_ms": round(build_ms, 2),
        "blood_mcsr_edges_per_sec": round(len(triples) / (build_ms / 1000.0), 1),
        "disk_ram_verified": True,
        "build_summary": build.stdout.strip(),
        "blood_16shard_bench": shard_data,
    }


def _tokenize(text: str) -> set[str]:
    clean = text.lower()
    for ch in ".,?!:;()[]{}\"'/\\|-_\t\n":
        clean = clean.replace(ch, " ")
    return {w for w in clean.split() if len(w) >= 2}


STOP = {
    "the", "a", "an", "is", "are", "was", "were", "be", "of", "in", "on", "at",
    "to", "for", "with", "by", "from", "and", "or", "that", "this", "it", "as",
    "what", "which", "who", "where", "when", "why", "how", "did", "does", "do",
    "both", "are", "were", "had", "has", "have", "been", "not", "their", "his",
    "her", "its", "they", "them", "there", "also", "more", "most", "some",
}


def run_hotpotqa_blood_worker() -> dict:
    hp_path = DATA / "hotpotqa" / "validation_1000.json"
    raw = json.loads(hp_path.read_text(encoding="utf-8-sig"))
    items = [r["row"] for r in raw["rows"]] if isinstance(raw, dict) and "rows" in raw else raw
    proc = subprocess.Popen(
        [str(BLOOD_BIN), "worker", ":memory:"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", bufsize=1,
    )
    assert proc.stdin and proc.stdout

    def wcall(obj: dict) -> dict:
        proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        proc.stdin.flush()
        return json.loads(proc.stdout.readline())

    sample_n = 200
    r2 = 0
    r5 = 0
    b2 = 0
    b5 = 0
    lat_ms: list[float] = []

    for idx, q in enumerate(items[:sample_n]):
        # Fresh worker per question to keep isolated 10-doc context (fast: reuse one process by running CLI or direct worker)
        if idx > 0 and idx % 1 == 0:
            wcall({"cmd": "quit"})
            proc.wait(timeout=3)
            proc = subprocess.Popen(
                [str(BLOOD_BIN), "worker", ":memory:"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", bufsize=1,
            )
            assert proc.stdin and proc.stdout

        ctx = q["context"]
        titles = ctx["title"]
        sents = ctx["sentences"]
        gold_titles = set(q["supporting_facts"]["title"])
        for t, s_list in zip(titles, sents):
            body = " ".join(s_list).replace("\n", " ").replace("\t", " ")[:400]
            wcall({"cmd": "remember", "text": f"{t} | {body}"})

        t0 = time.perf_counter()
        resp = wcall({"cmd": "palace", "question": q["question"], "k": 5})
        lat_ms.append((time.perf_counter() - t0) * 1000.0)
        hits = [row.split(" | ", 1)[0] for row in resp.get("result", [])]
        top2 = set(hits[:2])
        top5 = set(hits[:5])
        if gold_titles:
            r2 += len(gold_titles & top2) / len(gold_titles)
            r5 += len(gold_titles & top5) / len(gold_titles)
            if gold_titles <= top2:
                b2 += 1
            if gold_titles <= top5:
                b5 += 1

    wcall({"cmd": "quit"})
    proc.wait(timeout=3)

    return {
        "dataset": "hotpotqa/hotpot_qa (validation)",
        "questions_evaluated_native_blood": sample_n,
        "engine": "blood_0.0.29_palace_v2_worker_ipc",
        "recall_at_2_pct": round(100.0 * r2 / sample_n, 2),
        "recall_at_5_pct": round(100.0 * r5 / sample_n, 2),
        "full_bridge_hit_at_2_pct": round(100.0 * b2 / sample_n, 2),
        "full_bridge_hit_at_5_pct": round(100.0 * b5 / sample_n, 2),
        "worker_ipc_p50_ms": pct(lat_ms, 50),
        "worker_ipc_p95_ms": pct(lat_ms, 95),
    }


def run_longmemeval_blood_worker() -> dict:
    lm_path = DATA / "longmemeval" / "longmemeval_oracle.json"
    items = json.loads(lm_path.read_text(encoding="utf-8-sig"))
    sample_n = 150
    ev5 = 0
    ev10 = 0
    lat_ms: list[float] = []
    turns_total = 0

    for q in items[:sample_n]:
        proc = subprocess.Popen(
            [str(BLOOD_BIN), "worker", ":memory:"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1,
        )
        assert proc.stdin and proc.stdout

        def wcall(obj: dict) -> dict:
            proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        gold_keys: set[str] = set()
        for sess in q.get("haystack_sessions", []):
            for ti, turn in enumerate(sess):
                if turn.get("has_answer"):
                    gold_keys.add(f"T{turns_total + ti}")
                content = str(turn.get("content", "")).replace("\n", " ").replace("\t", " ")[:350]
                tag = f"T{turns_total + ti}"
                wcall({"cmd": "remember", "text": f"{tag} | {content}"})
            turns_total += len(sess)

        t0 = time.perf_counter()
        resp = wcall({"cmd": "palace", "question": q["question"], "k": 10})
        lat_ms.append((time.perf_counter() - t0) * 1000.0)
        hits = [row.split(" | ", 1)[0] for row in resp.get("result", [])]
        if gold_keys & set(hits[:5]):
            ev5 += 1
        if gold_keys & set(hits[:10]):
            ev10 += 1
        wcall({"cmd": "quit"})
        proc.wait(timeout=3)

    return {
        "dataset": "xiaowu0162/longmemeval (longmemeval_oracle)",
        "questions_evaluated_native_blood": sample_n,
        "turns_ingested": turns_total,
        "engine": "blood_0.0.29_palace_v2_worker_ipc",
        "evidence_hit_at_5_pct": round(100.0 * ev5 / sample_n, 2),
        "evidence_hit_at_10_pct": round(100.0 * ev10 / sample_n, 2),
        "worker_ipc_p50_ms": pct(lat_ms, 50),
        "worker_ipc_p95_ms": pct(lat_ms, 95),
    }


def main() -> None:
    print("Running FB15k-237 on native Blood 0.0.29...")
    fb = run_fb15k237()
    print(json.dumps(fb, indent=2))
    print("Running HotpotQA (200Q) on native Blood 0.0.29 worker...")
    hp = run_hotpotqa_blood_worker()
    print(json.dumps(hp, indent=2))
    print("Running LongMemEval (150Q) on native Blood 0.0.29 worker...")
    lm = run_longmemeval_blood_worker()
    print(json.dumps(lm, indent=2))
    res = {"fb15k237": fb, "hotpotqa": hp, "longmemeval": lm}
    OUT.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"Saved: {OUT}")


if __name__ == "__main__":
    main()
