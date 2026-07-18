import json
import time

import pytest

from slackagent.sessions import MAX_IDLE_SECONDS, SessionStore, session_key


def test_session_key_dm_vs_thread():
    assert session_key("D123", None) == "D123"
    assert session_key("C123", "1700.42") == "C123:1700.42"


async def test_set_get_clear_roundtrip(tmp_path):
    store = SessionStore(tmp_path / "s.json")
    store.load()
    assert store.get("a") is None
    assert store.owns("a") is False
    await store.set("a", "sess-1")
    assert store.get("a") == "sess-1"
    assert store.owns("a") is True
    assert len(store) == 1
    assert await store.clear("a") is True
    assert await store.clear("a") is False
    assert store.get("a") is None
    # clearing forgets the session but KEEPS ownership: the bot must still
    # answer plain replies in that thread after !new
    assert store.owns("a") is True


async def test_touch_claims_without_session(tmp_path):
    store = SessionStore(tmp_path / "s.json")
    store.load()
    await store.touch("C1:1.0")
    assert store.owns("C1:1.0") is True
    assert store.get("C1:1.0") is None
    await store.set("C1:1.0", "sess-2")
    await store.touch("C1:1.0")  # no-op: must not erase the session
    assert store.get("C1:1.0") == "sess-2"


async def test_null_session_ids_survive_reload(tmp_path):
    path = tmp_path / "s.json"
    store = SessionStore(path)
    store.load()
    await store.touch("owned-no-session")
    fresh = SessionStore(path)
    fresh.load()
    assert fresh.owns("owned-no-session") is True
    assert fresh.get("owned-no-session") is None


async def test_persists_across_instances(tmp_path):
    path = tmp_path / "s.json"
    store = SessionStore(path)
    store.load()
    await store.set("C1:1.0", "sess-9")

    fresh = SessionStore(path)
    fresh.load()
    assert fresh.get("C1:1.0") == "sess-9"


def test_load_corrupt_file_starts_empty(tmp_path):
    path = tmp_path / "s.json"
    path.write_text("{not json")
    store = SessionStore(path)
    store.load()
    assert len(store) == 0


def test_load_skips_malformed_and_stale_entries(tmp_path):
    now = int(time.time())
    path = tmp_path / "s.json"
    path.write_text(json.dumps({
        "good": {"session_id": "s1", "updated": now},
        "owned_no_session": {"session_id": None, "updated": now},
        "bad_not_dict": "just-a-string",
        "bad_session_type": {"session_id": 42, "updated": now},
        "no_timestamp": {"session_id": "s2"},
        "ancient": {"session_id": "s3", "updated": now - MAX_IDLE_SECONDS - 10},
    }))
    store = SessionStore(path)
    store.load()
    assert store.get("good") == "s1"
    assert store.owns("owned_no_session") and store.get("owned_no_session") is None
    assert not store.owns("bad_not_dict")
    assert not store.owns("bad_session_type")
    assert not store.owns("no_timestamp")
    assert not store.owns("ancient")
    assert len(store) == 2


async def test_remove_drops_ownership(tmp_path):
    store = SessionStore(tmp_path / "s.json")
    store.load()
    await store.set("C1:1.0", "s-1")
    assert await store.remove("C1:1.0") is True
    assert store.owns("C1:1.0") is False
    assert await store.remove("C1:1.0") is False


async def test_flush_failure_does_not_raise(tmp_path, monkeypatch):
    store = SessionStore(tmp_path / "s.json")
    store.load()

    def boom(*a, **kw):
        raise OSError("disk full")

    monkeypatch.setattr("slackagent.sessions.os.replace", boom)
    await store.set("k", "v")            # must not raise
    assert store.get("k") == "v"         # in-memory store still authoritative


async def test_missing_parent_dir_created(tmp_path):
    store = SessionStore(tmp_path / "deep" / "dir" / "s.json")
    store.load()
    await store.set("k", "v")
    fresh = SessionStore(tmp_path / "deep" / "dir" / "s.json")
    fresh.load()
    assert fresh.get("k") == "v"
