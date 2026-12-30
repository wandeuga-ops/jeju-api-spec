"""API마다 정상 1개, 틀린 요청 2개 = 9개. 여기에 5개를 더했다(목록은 README)."""
import pytest
from fastapi.testclient import TestClient

import main

AUTH = {"Authorization": "Bearer test-token"}
USER = {
    "email": "staff@example.com",
    "password": "jeju-pass-2026",
    "name": "김담당",
    "organization": "제주 관광 기관",
}
ISSUE = {
    "category": "소비",
    "year_month": "2026-03",
    "title": "외국인 소비 급증 확인 요청",
    "description": "2026년 3월부터 외국인 관광 소비가 약 1.8배로 늘었습니다.",
}


@pytest.fixture
def client():
    for store in (main.USERS, main.ALERTS, main.ISSUES, main.TOKENS):
        store.clear()
    main.TOKENS["test-token"] = 1
    return TestClient(main.app)


def alert():
    return {"target_month": main.forecast_months()[0], "level": "한산", "threshold_pct": 5}


# ---------------------------------------------------------------- 담당자 가입
def test_user_ok(client):
    res = client.post("/api/users", json=USER)
    assert res.status_code == 201
    assert set(res.json()) == {"id", "email", "name", "organization", "created_at"}
    assert main.USERS[0]["role"] == "staff"
    assert main.USERS[0]["password_hash"] != USER["password"]


def test_user_cannot_choose_role(client):
    res = client.post("/api/users", json={**USER, "role": "admin"})
    assert res.status_code == 422
    assert main.USERS == []


def test_user_short_password_is_not_echoed(client):
    res = client.post("/api/users", json={**USER, "password": "abc123"})
    assert res.status_code == 422
    assert "abc123" not in res.text


@pytest.mark.parametrize("password", ["  jeju-pass-2026  ", "jeju pass 2026", "비밀번호여덟글자"])
def test_user_password_characters(client, password):
    res = client.post("/api/users", json={**USER, "password": password})
    assert res.status_code == 422
    assert main.USERS == []


# ---------------------------------------------------------------- 홍보 시기 알림 등록
def test_alert_ok(client):
    res = client.post("/api/alerts", json=alert(), headers=AUTH)
    assert res.status_code == 201
    assert res.json()["level"] == "한산"
    assert res.json()["threshold_pct"] == 5


def test_alert_busy_and_quiet_are_separate(client):
    client.post("/api/alerts", json=alert(), headers=AUTH)
    res = client.post("/api/alerts", json={**alert(), "level": "붐빔"}, headers=AUTH)
    assert res.status_code == 201
    assert len(main.ALERTS) == 2


def test_alert_without_login(client):
    res = client.post("/api/alerts", json=alert())
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"


def test_alert_threshold_too_small(client):
    res = client.post("/api/alerts", json={**alert(), "threshold_pct": 3}, headers=AUTH)
    assert res.status_code == 422


# ---------------------------------------------------------------- 데이터 이상 신고
def test_issue_ok(client):
    res = client.post("/api/data-issues", json=ISSUE, headers=AUTH)
    assert res.status_code == 201
    assert res.json()["status"] == "접수"
    assert res.json()["reporter_id"] == 1


def test_issue_unknown_category(client):
    res = client.post("/api/data-issues", json={**ISSUE, "category": "맛집"}, headers=AUTH)
    assert res.status_code == 422


def test_issue_month_out_of_range(client):
    res = client.post("/api/data-issues", json={**ISSUE, "year_month": "2019-12"}, headers=AUTH)
    assert res.status_code == 422


def test_issue_duplicate(client):
    client.post("/api/data-issues", json=ISSUE, headers=AUTH)
    res = client.post("/api/data-issues", json=ISSUE, headers=AUTH)
    assert res.status_code == 409
    assert len(main.ISSUES) == 1


# ---------------------------------------------------------------- 공통 에러
def test_unknown_error_has_common_shape(client, monkeypatch, caplog):
    def broken(password):
        raise RuntimeError("secret-internal")

    monkeypatch.setattr(main, "hash_password", broken)
    caplog.set_level("INFO", logger="jeju-api")
    res = TestClient(main.app, raise_server_exceptions=False).post("/api/users", json=USER)
    body = res.json()
    assert res.status_code == 500
    assert set(body) == {"code", "message", "trace_id"}
    assert body["code"] == "INTERNAL"
    assert res.headers["X-Trace-Id"] == body["trace_id"]
    logs = [r.getMessage() for r in caplog.records if r.name == "jeju-api"]
    assert any(body["trace_id"] in line and "RuntimeError" in line for line in logs)
    assert "secret-internal" not in res.text + "".join(logs)


def test_docs_show_real_errors(client):
    paths = client.get("/openapi.json").json()["paths"]
    expected = {
        "/api/users": {"409", "422", "500"},
        "/api/alerts": {"401", "409", "422", "500"},
        "/api/data-issues": {"401", "409", "422", "500"},
    }
    for path, statuses in expected.items():
        responses = paths[path]["post"]["responses"]
        assert set(responses) == statuses | {"201"}
        for status in statuses:
            schema = responses[status]["content"]["application/json"]["schema"]
            assert schema["$ref"].endswith("/ErrorOut")
