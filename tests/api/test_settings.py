"""Contract tests for the read-only privacy settings endpoint."""

import asyncio
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.config.settings import Settings


def _read_settings(application) -> tuple[int, dict[str, object]]:
    async def run() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            response = await client.get("/api/v1/settings")
            return response.status_code, response.json()

    return asyncio.run(run())


def test_settings_reports_ephemeral_mode_by_default() -> None:
    application = create_app(settings=Settings(_env_file=None, environment="test"))

    status_code, payload = _read_settings(application)

    assert status_code == 200
    assert payload == {
        "persistence_mode": "ephemeral",
        "change_requires_restart": True,
    }
    assert application.state.conversation_database is None


def test_settings_reports_local_mode_without_exposing_database_path(tmp_path: Path) -> None:
    database_path = tmp_path / "private" / "akepson.sqlite3"
    settings = Settings(
        _env_file=None,
        environment="test",
        persistence_mode="local",
        database_path=database_path,
    )
    application = create_app(settings=settings)

    try:
        status_code, payload = _read_settings(application)
    finally:
        application.state.conversation_database.close()

    assert status_code == 200
    assert payload == {
        "persistence_mode": "local",
        "change_requires_restart": True,
    }
    assert database_path.is_file()
    assert str(database_path) not in str(payload)
