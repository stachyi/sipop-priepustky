import json

import pytest

pytestmark = pytest.mark.django_db


def test_manifest(client):
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/manifest+json"
    data = json.loads(response.content)
    assert data["name"] == "SIPOP Priepustky"
    assert data["start_url"] == "/"
    assert data["display"] == "standalone"
    sizes = {icon["sizes"] for icon in data["icons"]}
    assert {"192x192", "512x512"} <= sizes


def test_service_worker(client):
    response = client.get("/sw.js")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/javascript")
    body = response.content.decode()
    assert "/offline/" in body
    assert "push" in body


def test_offline_page_without_login(client):
    response = client.get("/offline/")
    assert response.status_code == 200
    assert "Si bez pripojenia" in response.content.decode()


def test_base_template_links_manifest(client):
    html = client.get("/prihlasenie/").content.decode()
    assert 'rel="manifest"' in html


def test_service_worker_cache_version_follows_assets(client, monkeypatch):
    from core import pwa

    first = client.get("/sw.js").content.decode()
    assert 'const CACHE = "sipop-v1"' not in first
    assert "/static/css/app.css" in first

    monkeypatch.setattr(pwa, "_cache_version", lambda: "changed12345")
    second = client.get("/sw.js").content.decode()
    assert 'const CACHE = "sipop-changed12345"' in second


def test_favicon_ico_points_to_app_icon(client):
    response = client.get("/favicon.ico")

    assert response.status_code == 301
    assert response["Location"].endswith("icons/favicon.png")
