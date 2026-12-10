"""The HTTP API on an empty database, for everything that needs no model."""

import pytest
from fastapi.testclient import TestClient

from piix_talk import llm
from piix_talk.api.schemas import local_host
from piix_talk.app import app

LOCAL = "http://127.0.0.1:8765"


@pytest.fixture(scope="module")
def client():
    with TestClient(app, base_url=LOCAL) as c:
        yield c


def test_index_serves_the_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "PIIX Talk" in res.text


def test_meta_lists_the_cast(client):
    meta = client.get("/api/meta").json()
    assert set(meta["people"]) == {"sam", "jordan", "morgan", "alex", "priya", "taylor"}
    assert set(meta["channels"]) == {"team", "acme", "random"}


def test_profile_round_trip(client):
    assert client.put("/api/profile", json={"name": "Linh"}).status_code == 200
    assert client.get("/api/profile").json()["name"] == "Linh"
    assert client.put("/api/profile", json={"name": "<script>"}).status_code == 422


def test_status_busy_and_back(client):
    busy = client.put("/api/status", json={"status": "busy", "minutes": 30}).json()
    assert busy["status"] == "busy" and busy["until"]
    assert client.put("/api/status", json={"status": "online"}).json() == {"status": "online", "until": None}


def test_unknown_thread_is_404(client):
    assert client.get("/api/threads/person/nobody").status_code == 404


def test_empty_thread(client):
    assert client.get("/api/threads/person/jordan").status_code == 200


def test_review_and_progress_on_empty_data(client):
    summary = client.get("/api/review/summary").json()
    assert summary["due"] == 0
    assert client.get("/api/progress", params={"tz": 420}).status_code == 200
    assert client.get("/api/mistakes").status_code == 200


def test_other_hosts_are_refused(client):
    res = client.get("/api/meta", headers={"Host": "evil.example:8765"})
    assert res.status_code == 403


def test_cross_origin_writes_are_refused(client):
    res = client.put("/api/pace", json={"pace": "slow"}, headers={"Origin": "https://evil.example"})
    assert res.status_code == 403
    res = client.put("/api/pace", json={"pace": "slow"}, headers={"Origin": LOCAL})
    assert res.status_code == 200


def test_cross_site_writes_without_origin_are_refused(client):
    res = client.put("/api/pace", json={"pace": "slow"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert res.status_code == 403
    res = client.put("/api/pace", json={"pace": "slow"}, headers={"Sec-Fetch-Site": "same-origin"})
    assert res.status_code == 200


def test_pages_cannot_be_framed_or_load_other_sites(client):
    headers = client.get("/").headers
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-frame-options"] == "DENY"


def test_lmstudio_address_stays_on_this_computer_or_network(client):
    assert local_host("127.0.0.1") and local_host("localhost") and local_host("192.168.1.20")
    assert not local_host("8.8.8.8")
    res = client.put("/api/lmstudio", json={"url": "http://8.8.8.8:1234/v1"})
    assert res.status_code == 422
    assert "mạng nội bộ" in res.json()["detail"][0]["msg"]


def test_lmstudio_address_can_be_changed_and_reset(client):
    start = client.get("/api/lmstudio").json()
    assert start["url"] == start["default"]
    bad = client.put("/api/lmstudio", json={"url": "ftp://somewhere"})
    assert bad.status_code == 422
    assert "http://" in bad.json()["detail"][0]["msg"]
    # Nothing listens on port 1: saved anyway, reported as not reachable.
    res = client.put("/api/lmstudio", json={"url": "http://127.0.0.1:1/v1/"}).json()
    assert res == {"url": "http://127.0.0.1:1/v1", "ok": False, "error": res["error"]}
    assert client.get("/api/lmstudio").json()["url"] == "http://127.0.0.1:1/v1"
    assert client.get("/api/models").status_code == 502
    client.put("/api/lmstudio", json={"url": ""})
    assert client.get("/api/lmstudio").json()["url"] == start["default"]


async def only_e4b() -> list[str]:
    return ["google/gemma-4-e4b", "someone/untested-model"]


async def downloading(model: str, variant: str) -> dict:
    return {"job_id": "job_1", "status": "downloading", "total_size_bytes": 100, "asked": f"{model}@{variant}"}


async def serves_4bit() -> dict[str, str]:
    return {"google/gemma-4-12b": "4bit"}


async def e4b_and_12b() -> list[str]:
    return ["google/gemma-4-e4b", "google/gemma-4-12b"]


def test_models_lists_only_tested_ones_with_what_is_downloaded(client, monkeypatch):
    monkeypatch.setattr(llm, "list_models", only_e4b)
    monkeypatch.setattr(llm, "selected_variants", serves_4bit)
    data = client.get("/api/models").json()
    assert data["current"] == "google/gemma-4-e4b"
    assert [(m["id"], m["downloaded"]) for m in data["models"]] == [
        ("google/gemma-4-e4b", True),
        ("google/gemma-4-12b", False),
        ("google/gemma-4-26b-a4b-qat", False),
    ]
    assert client.put("/api/models", json={"model": "someone/untested-model"}).status_code == 422


def test_download_starts_a_job_for_a_tested_model_only(client, monkeypatch):
    monkeypatch.setattr(llm, "download", downloading)
    res = client.post("/api/models/download", json={"model": "google/gemma-4-12b"})
    assert res.json()["job_id"] == "job_1"
    assert res.json()["asked"] == "google/gemma-4-12b@6bit"
    assert client.post("/api/models/download", json={"model": "x/y"}).status_code == 422
    assert client.get("/api/models/download/..%2Fsecret").status_code == 404


def test_a_model_shows_the_build_lm_studio_serves_next_to_the_one_measured(client, monkeypatch):
    monkeypatch.setattr(llm, "list_models", e4b_and_12b)
    monkeypatch.setattr(llm, "selected_variants", serves_4bit)
    twelve = next(m for m in client.get("/api/models").json()["models"] if m["id"] == "google/gemma-4-12b")
    assert (twelve["variant"], twelve["serves"]) == ("6bit", "4bit")
