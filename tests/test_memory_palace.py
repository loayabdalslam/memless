from memless.storage.blood_store import BloodGraphStore


def test_blood_memory_palace_spreading_activation():
    store = BloodGraphStore(":memory:")
    try:
        store.blood_call({"cmd": "remember", "text": "American History X | Film directed by Tony Kaye."})
        store.blood_call({"cmd": "remember", "text": "Tony Kaye | British director born in London."})
        store.blood_call({"cmd": "remember", "text": "Breakfast | Banana pancakes"})
        store.blood_call({"cmd": "remember", "text": "Arabic | أحمد يكتب الكود بلغة Blood في مشروع Memless."})

        hits = store.blood_palace("American History X", k=2)
        assert len(hits) == 2
        assert any("Tony Kaye" in h or "London" in h for h in hits)

        ar_hits = store.blood_palace("مشروع Memless لغة Blood", k=2)
        assert ar_hits and "Memless" in ar_hits[0]
    finally:
        store.close()
