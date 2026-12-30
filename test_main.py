"""API마다 정상 1개, 틀린 요청 2개 = 9개. 여기에 붐빔 알림 1개와 중복 신고 1개를 더했다."""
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
    assert set(res.json()) == {"id", "email", "name", "organization", "role", "created_at"}
    assert res.json()["role"] == "staff"
    assert main.USERS[0]["password_hash"] != USER["password"]


def test_user_cannot_choose_role(client):
    res = client.post("/api/users", json={**USER, "role": "admin"})
    assert res.status_code == 422
    assert main.USERS == []


def test_user_short_password_is_not_echoed(client):
    res = client.post("/api/users", json={**USER, "password": "abc123"})
    assert res.status_code == 422
    assert "abc123" not in res.text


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
