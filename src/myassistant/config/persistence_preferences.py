"""Atomic storage for the user's local persistence preference."""

import json
import os
import tempfile
from pathlib import Path
from typing import Literal

type PersistenceMode = Literal["ephemeral", "local"]


class PersistencePreferencesError(RuntimeError):
    """Raised when the local persistence preference cannot be read or written."""


class PersistencePreferencesStore:
    """Read and atomically update a small, private JSON preference document."""

    def __init__(self, path: Path) -> None:
        self.path = path.expanduser()

    def load(self) -> PersistenceMode | None:
        """Return the saved mode, or None when no UI preference exists yet."""
        if self.path.is_symlink():
            raise PersistencePreferencesError(
                "The persistence settings file must not be a symlink."
            )
        if not self.path.exists():
            return None
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PersistencePreferencesError(
                "The local persistence settings file could not be read."
            ) from exc
        if not isinstance(document, dict) or document.get("format_version") != 1:
            raise PersistencePreferencesError(
                "The local persistence settings file has an unsupported format."
            )

        mode = document.get("persistence_mode")
        if mode == "ephemeral":
            return "ephemeral"
        if mode == "local":
            return "local"
        raise PersistencePreferencesError(
            "The local persistence settings file has an unsupported format."
        )

    def save(self, mode: PersistenceMode) -> None:
        """Replace the preference atomically and restrict the file to its owner."""
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{self.path.name}.",
            suffix=".tmp",
            dir=self.path.parent,
        )
        temporary_path = Path(temporary_name)
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(
                    {"format_version": 1, "persistence_mode": mode},
                    stream,
                    ensure_ascii=False,
                    indent=2,
                )
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, self.path)
            self._sync_parent_directory()
        except OSError as exc:
            try:
                os.close(descriptor)
            except OSError:
                pass
            temporary_path.unlink(missing_ok=True)
            raise PersistencePreferencesError(
                "The local persistence setting could not be saved."
            ) from exc

    def clear(self) -> None:
        """Remove the saved preference so environment/default selection is used again."""
        try:
            self.path.unlink(missing_ok=True)
            self._sync_parent_directory()
        except OSError as exc:
            raise PersistencePreferencesError(
                "The local persistence setting could not be removed."
            ) from exc

    def _sync_parent_directory(self) -> None:
        """Best-effort directory sync so an atomic rename survives a system crash."""
        if not hasattr(os, "O_DIRECTORY"):
            return
        try:
            descriptor = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        except OSError:
            pass
