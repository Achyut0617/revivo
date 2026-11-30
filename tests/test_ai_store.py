from revivo.engine.ai.store import MAX_HISTORY, ProfileStore, device_key, fresh


def test_device_key_is_safe_and_stable():
    assert device_key("xiaomi", "22041216I") == "xiaomi-22041216i"
    assert device_key("samsung", "SM-A/../x y") == "samsung-sm-a_x_y"
    assert device_key("", "") == "unknown-unknown"


def test_missing_file_is_fresh(tmp_path):
    assert ProfileStore(tmp_path).load("xiaomi-x") == fresh()


def test_roundtrip(tmp_path):
    st = ProfileStore(tmp_path)
    p = fresh()
    p["actions"]["remove"] = {"alpha": 2, "beta": 1}
    path = st.save("xiaomi-x", p)
    assert path.parent == tmp_path / ".revivo" / "ai"
    assert st.load("xiaomi-x")["actions"]["remove"] == {"alpha": 2, "beta": 1}


def test_corrupt_or_wrong_shape_resets(tmp_path):
    st = ProfileStore(tmp_path)
    st.dir.mkdir(parents=True)
    for bad in ("not json", "[]", '{"version": 99}',
                '{"version": 1, "actions": {"a": {"alpha": -1, "beta": 0}}, "history": [], "pending": null}',
                '{"version": 1, "actions": {}, "history": [], "pending": 5}'):
        st.path("xiaomi-x").write_text(bad, encoding="utf-8")
        assert st.load("xiaomi-x") == fresh()


def test_history_is_capped(tmp_path):
    st = ProfileStore(tmp_path)
    p = fresh()
    p["history"] = [{"n": i} for i in range(MAX_HISTORY + 10)]
    st.save("k-m", p)
    h = st.load("k-m")["history"]
    assert len(h) == MAX_HISTORY and h[-1] == {"n": MAX_HISTORY + 9}


def test_no_tmp_files_left(tmp_path):
    st = ProfileStore(tmp_path)
    st.save("k-m", fresh())
    assert [f.suffix for f in st.dir.iterdir()] == [".json"]
