"""Contract tests for the same-origin browser client."""

from fastapi.testclient import TestClient

from myassistant.api.app import create_app
from myassistant.config.settings import Settings


def test_browser_client_and_assets_are_served_by_the_api() -> None:
    application = create_app(settings=Settings(_env_file=None))

    with TestClient(application) as client:
        page = client.get("/")
        stylesheet = client.get("/assets/app.css")
        script = client.get("/assets/app.js")

    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'lang="fr"' in page.text
    assert "/assets/app.css" in page.text
    assert "/assets/app.js" in page.text

    assert stylesheet.status_code == 200
    assert "text/css" in stylesheet.headers["content-type"]
    assert ".message-user" in stylesheet.text

    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]
    assert 'const API_BASE = "/api/v1";' in script.text
    assert "message.delta" in script.text
    assert "localStorage" not in script.text
    assert "sessionStorage" not in script.text
