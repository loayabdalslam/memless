from memless.storage.blood_store import BloodGraphStore


def test_blood_sharded_engine_and_tenant_isolation():
    store = BloodGraphStore(":memory:")
    try:
        assert store.backend == "blood"
        s1 = store.blood_shard_put("agent_999_888", "10", "42")
        s2 = store.blood_shard_put("agent_000_001", "10", "99")
        assert 0 <= s1 < 16
        assert 0 <= s2 < 16
        assert store.blood_shard_neighbors("agent_999_888", "10") == ["42"]
        assert store.blood_shard_neighbors("agent_000_001", "10") == ["99"]
        st = store.blood_shard_stats()
        assert st["num_shards"] == 16
        assert st["total_sources"] >= 2
    finally:
        store.close()
