"""Tests for durable persistence preference storage."""

import json
import stat

import pytest

from myassistant.config.persistence_preferences import (
    PersistencePreferencesError,
    PersistencePreferencesStore,
)


def test_missing_preferences_use_no_saved_override(tmp_path) -> None:
    store = PersistencePreferencesStore(tmp_path / "settings.json")

    assert store.load() is None
    assert not (tmp_path / "settings.json").exists()


def test_save_and_load_mode_atomically_with_private_file_permissions(tmp_path) -> None:
    path = tmp_path / "private" / "settings.json"
    store = PersistencePreferencesStore(path)

    store.save("local")

    assert store.load() == "local"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "format_version": 1,
        "persistence_mode": "local",
    }
    assert list(path.parent.glob("*.tmp")) == []


def test_clear_removes_saved_override(tmp_path) -> None:
    store = PersistencePreferencesStore(tmp_path / "settings.json")
    store.save("local")

    store.clear()

    assert store.load() is None


def test_invalid_preferences_fail_closed(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"format_version": 1, "persistence_mode": "unknown"}', encoding="utf-8")

    with pytest.raises(PersistencePreferencesError, match="unsupported format"):
        PersistencePreferencesStore(path).load()


def test_symlink_preferences_are_rejected(tmp_path) -> None:
    target = tmp_path / "target.json"
    target.write_text('{"format_version": 1, "persistence_mode": "local"}', encoding="utf-8")
    link = tmp_path / "settings.json"
    link.symlink_to(target)

    with pytest.raises(PersistencePreferencesError, match="symlink"):
        PersistencePreferencesStore(link).load()
