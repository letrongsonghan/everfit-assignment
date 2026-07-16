"""Scaffolding smoke tests: the app boots, health reports config, routes are registered.

No network or API keys required (prompts fall back to committed templates).
"""
from fastapi.testclient import TestClient

from app.main import app


def test_health_ok():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["llm_model"]  # non-empty
        # Prompts load from committed fallbacks when LangSmith is disabled.
        assert body["prompts"]["rag_answer"] == "fallback"
        # index_warmed reflects the process-global vectorstore cache; assert it's exposed
        # as a bool (its value depends on whether other tests warmed the cache first).
        assert isinstance(body["index_warmed"], bool)


def test_feature_routes_registered():
    with TestClient(app) as client:
        paths = client.get("/openapi.json").json()["paths"]
        for path in ("/ask", "/analyze", "/coach", "/admin/prompts/reload", "/health"):
            assert path in paths


def test_prompt_reload_without_langsmith_is_graceful():
    with TestClient(app) as client:
        resp = client.post("/admin/prompts/reload")
        assert resp.status_code == 200
        assert resp.json()["detail"]["enabled"] is False
