import subprocess
import tempfile
from pathlib import Path

from memless.storage.blood_store import BloodGraphStore, _find_blood_binary


def test_blood_compressed_csr_and_disk_seek():
    binary = _find_blood_binary()
    assert binary is not None
    with tempfile.TemporaryDirectory() as tmpdir:
        tsv = Path(tmpdir) / "graph.tsv"
        mcsr = Path(tmpdir) / "graph.mcsr"
        tsv.write_text("0 1 0 0\n1 2 0 0\n0 3 2 6\n", encoding="utf-8")
        r = subprocess.run([binary, "csr", "build", str(tsv), str(mcsr)], capture_output=True, text=True, check=True)
        assert "edges=3" in r.stdout
        assert mcsr.stat().st_size > 0
        disk = subprocess.run([binary, "csr", "disk", str(mcsr), "0", "3"], capture_output=True, text=True, check=True)
        assert "[1,3]" in disk.stdout.strip()
        bfs = subprocess.run([binary, "csr", "bfs", str(mcsr), "0", "6", "2"], capture_output=True, text=True, check=True)
        assert "2" in bfs.stdout


def test_blood_256bit_popcnt_and_hybrid_rrf():
    store = BloodGraphStore(":memory:")
    try:
        store.blood_call({"cmd": "remember", "text": "OrderService switched to Dragonfly cache"})
        store.blood_call({"cmd": "remember", "text": "Breakfast banana pancakes with maple syrup"})
        res = store.blood_call({"cmd": "binary256", "question": "Dragonfly cache", "k": 2})
        assert res and res["ok"]
        assert "Dragonfly" in res["result"][0]
        hres = store.blood_hybrid("OrderService Dragonfly", k=2)
        assert "Dragonfly" in hres[0]
    finally:
        store.close()


def test_blood_dsl_and_routing_over_worker():
    store = BloodGraphStore(":memory:")
    try:
        store.blood_call({"cmd": "remember", "text": "OrderService uses Redis."})
        store.blood_call({"cmd": "remember", "text": "OrderService depends on AuthService."})
        store.blood_call({"cmd": "remember", "text": "AuthService uses Postgres."})
        store.blood_call({"cmd": "record", "run_id": "r1", "kind": "tool", "name": "lookup", "target": "src1"})
        store.blood_call({"cmd": "record", "run_id": "r1", "kind": "tool", "name": "calc", "target": "src2"})
        agg = store.blood_route("How many tools were called?")
        assert agg["strategy_used"] == "dsl"
        assert agg["metadata"]["node_count"] == 2
        sp = store.blood_dsl({"operation": "shortest_path", "seed_entities": ["OrderService", "Postgres"], "max_hops": 4})
        assert sp["metadata"]["path_length"] == 2
        assert "AuthService" in sp["answer"]
    finally:
        store.close()
