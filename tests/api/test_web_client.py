"""Contract tests for the same-origin browser client."""

import asyncio

from httpx import ASGITransport, AsyncClient, Response

from myassistant.api.app import create_app
from myassistant.config.settings import Settings


def test_browser_client_and_assets_are_served_by_the_api() -> None:
    application = create_app(settings=Settings(_env_file=None, environment="test"))

    async def fetch_resources() -> tuple[Response, Response, Response]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            page = await client.get("/")
            stylesheet = await client.get("/assets/app.css")
            script = await client.get("/assets/app.js")
            return page, stylesheet, script

    page, stylesheet, script = asyncio.run(fetch_resources())

    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'lang="fr"' in page.text
    assert "<title>Akepson — Assistant local</title>" in page.text
    assert "<strong>Akepson</strong>" in page.text
    assert "/assets/app.css" in page.text
    assert "/assets/app.js" in page.text

    assert stylesheet.status_code == 200
    assert "text/css" in stylesheet.headers["content-type"]
    assert ".message-user" in stylesheet.text

    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]
    assert 'id="auth-form"' in page.text
    assert "Authorization" in script.text
    assert 'const API_BASE = "/api/v1";' in script.text
    assert "message.delta" in script.text
    assert '"Akepson"' in script.text
    assert 'API_BASE + "/conversations"' in script.text
    assert 'API_BASE + "/conversations/"' in script.text
    assert "openConversation" in script.text
    assert "renameConversation" in script.text
    assert "exportConversation" in script.text
    assert "exportAllConversations" in script.text
    assert "deleteAllConversations" in script.text
    assert "loadPersistenceSettings" in script.text
    assert 'API_BASE + "/settings"' in script.text
    assert 'id="storage-mode-label"' in page.text
    assert 'id="enable-history-button"' in page.text
    assert 'id="disable-history-button"' in page.text
    assert 'id="delete-local-history-button"' in page.text
    assert 'API_BASE + "/settings/persistence"' in script.text
    assert 'API_BASE + "/settings/persistence/history"' in script.text
    assert "deleteLocalHistory" in script.text
    assert 'method: "PUT"' in script.text
    assert "changePersistenceMode" in script.text
    assert ".storage-panel" in stylesheet.text
    assert ".storage-panel-actions" in stylesheet.text
    assert 'id="export-history-button"' in page.text
    assert 'id="clear-history-button"' in page.text
    assert 'method: "PATCH"' in script.text
    assert ".conversation-rename" in stylesheet.text
    assert "localStorage" not in script.text
    assert "sessionStorage" not in script.text

    assert 'id="memory-panel"' in page.text
    assert 'id="memory-form"' in page.text
    assert 'id="memory-consent"' in page.text
    assert 'id="memory-list"' in page.text
    assert "loadMemories" in script.text
    assert "saveMemory" in script.text
    assert "exportMemories" in script.text
    assert "deleteAllMemories" in script.text
    assert 'API_BASE + "/memories"' in script.text
    assert 'API_BASE + "/memories/export"' in script.text
