"""End-to-end FastAPI API flow tests."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app


def test_full_api_flow_and_new_run_reset(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app.state.db_path = str(tmp_path / "api_test.db")

    with TestClient(app) as client:
        # 1. Serve index, static assets & health
        home = client.get("/")
        assert home.status_code == 200
        assert "BinarySearch Socratic Companion" in home.text
        assert "Initial values of <code>low</code> and <code>high</code>" in home.text
        assert "Number of middle elements inspected" in home.text
        assert 'id="cover-page"' in home.text
        assert 'id="start-practice-btn"' in home.text
        assert 'id="theme-toggle-btn"' in home.text
        assert 'class="bs-flowchart"' in home.text
        assert '>Send</button>' in home.text

        css_resp = client.get("/static/styles.css")
        assert css_resp.status_code == 200
        assert 'data-theme="dark"' in css_resp.text

        js_resp = client.get("/static/app.js")
        assert js_resp.status_code == 200
        assert "renderSolutionSheet" in js_resp.text
        assert "renderRangeStrip" in js_resp.text

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        # 2. Start Run 1
        create_resp = client.post("/api/runs")
        assert create_resp.status_code == 201
        data = create_resp.json()
        run_id = data["run"]["id"]
        assert data["practice_array"] == [3, 8, 12, 17, 23, 31, 38, 42, 56]
        assert data["practice_target"] == 31
        assert data["run"]["turn_count"] == 0
        assert data["run"]["status"] == "active"

        # 3. Turn 1: incorrect -> Hint 1 + fallback notice
        t1 = client.post(f"/api/runs/{run_id}/turn", json={"message": "I will scan from index 0 linearly"})
        assert t1.status_code == 200
        t1_json = t1.json()
        assert t1_json["run"]["turn_count"] == 1
        assert t1_json["run"]["hint_count"] == 1
        assert t1_json["run"]["is_fallback"] is True
        assert t1_json["fallback_notice"] == "Fallback Mode (AI service unavailable)"

        # 4. Turn 2: partial -> Hint 2
        t2 = client.post(f"/api/runs/{run_id}/turn", json={"message": "mid is 4 which is 23, so low = 5"})
        assert t2.status_code == 200
        assert t2.json()["run"]["turn_count"] == 2
        assert t2.json()["run"]["hint_count"] == 2

        # 5. Turn 3: still incomplete -> reveals solution + Getting Started
        t3 = client.post(f"/api/runs/{run_id}/turn", json={"message": "maybe index 7?"})
        assert t3.status_code == 200
        t3_json = t3.json()
        assert t3_json["run"]["turn_count"] == 3
        assert t3_json["run"]["status"] == "completed"
        assert t3_json["run"]["understanding_label"] == "Getting Started"

        # 6. Turn 4 rejected cleanly
        t4 = client.post(f"/api/runs/{run_id}/turn", json={"message": "one more try"})
        assert t4.status_code == 409

        # 7. Start New Run resets everything cleanly
        run2_resp = client.post("/api/runs")
        assert run2_resp.status_code == 201
        r2 = run2_resp.json()
        assert r2["run"]["id"] != run_id
        assert r2["run"]["turn_count"] == 0
        assert r2["run"]["hint_count"] == 0
        assert r2["run"]["clarification_used"] == 0
        assert r2["run"]["status"] == "active"
        assert len(r2["messages"]) == 1

        # 8. Show Solution action on Run 2
        sol = client.post(f"/api/runs/{r2['run']['id']}/turn", json={"message": "", "action": "show_solution"})
        assert sol.status_code == 200
        sol_json = sol.json()
        assert sol_json["run"]["status"] == "completed"
        assert sol_json["run"]["understanding_label"] == "Getting Started"
        assert sol_json["run"]["turn_count"] == 1

        # 9. Invalid run_id, oversized payload, 413 body limit, & security headers
        assert home.headers["X-Content-Type-Options"] == "nosniff"
        assert home.headers["X-Frame-Options"] == "DENY"
        assert home.headers["Cross-Origin-Opener-Policy"] == "same-origin"
        assert "Strict-Transport-Security" in home.headers
        assert "Content-Security-Policy" in home.headers
        assert health.headers["Cache-Control"] == "no-store"

        bad_id = client.get("/api/runs/not-a-valid-uuid")
        assert bad_id.status_code == 400

        oversized = client.post(f"/api/runs/{r2['run']['id']}/turn", json={"message": "x" * 2001})
        assert oversized.status_code == 422

        huge_body = client.post(
            f"/api/runs/{r2['run']['id']}/turn",
            content=b'{"message": "' + b"a" * 17000 + b'"}',
            headers={"Content-Type": "application/json"},
        )
        assert huge_body.status_code == 413
