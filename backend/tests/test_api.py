import os
os.environ["DATABASE_URL"] = "sqlite:///./test_hazer.db"
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-tests"

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, engine

client = TestClient(app)

@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield

def register(email):
    return client.post("/api/v1/auth/register", json={
        "email": email, "password": "StrongPass123!", "display_name": "Test"
    })

def test_first_account_admin_and_second_user_isolated():
    a = register("admin@example.com")
    b = register("user@example.com")
    assert a.status_code == 201 and a.json()["user"]["role"] == "admin"
    assert b.status_code == 201 and b.json()["user"]["role"] == "user"
    ah = {"Authorization": f"Bearer {a.json()['access_token']}"}
    bh = {"Authorization": f"Bearer {b.json()['access_token']}"}
    created = client.post("/api/v1/groups", headers=ah, json={"name":"گروه مدیر"})
    assert created.status_code == 201
    assert client.get("/api/v1/groups", headers=bh).json() == []
    assert client.get("/api/v1/analytics/summary", headers=ah).json()["scope"] == "system"
    assert client.get("/api/v1/analytics/summary", headers=bh).json()["scope"] == "personal"
    assert client.get("/api/v1/admin/users", headers=bh).status_code == 403
    admin_users = client.get("/api/v1/admin/users", headers=ah).json()
    assert "password_hash" not in admin_users[0]

def test_owner_id_cannot_be_forged():
    response = register("owner@example.com")
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    group = client.post("/api/v1/groups", headers=headers, json={"name":"mine","owner_id":9999})
    assert group.status_code == 201
    assert group.json()["owner_id"] != 9999

def test_login_rejects_bad_password():
    register("login@example.com")
    response = client.post("/api/v1/auth/login", json={"email":"login@example.com","password":"wrong"})
    assert response.status_code == 401

def test_excluded_keywords_override_included_keywords():
    account = register("rules@example.com")
    headers = {"Authorization": f"Bearer {account.json()['access_token']}"}
    rule = client.post("/api/v1/rules", headers=headers, json={
        "title": "قانون حضور",
        "include_keywords": ["حاضر"],
        "exclude_keywords": ["غایب"],
        "mode": "manual",
        "enabled": True
    })
    assert rule.status_code == 201
    result = client.post("/api/v1/rules/evaluate", headers=headers, json={
        "rule_id": rule.json()["id"],
        "text": "من حاضر هستم اما غایب نیستم"
    })
    assert result.status_code == 200
    assert result.json()["decision"] == "excluded"
    assert result.json()["action_taken"] is False

def test_desktop_snapshot_maps_shared_groups_rules_and_schedules():
    account = register("sync@example.com")
    headers = {"Authorization": f"Bearer {account.json()['access_token']}"}
    snapshot = {
        "backup_meta": {"product": "HAZER Pro Ultra", "format": 1},
        "app": "روبیکا",
        "include": "حاضر",
        "exclude": "غایب",
        "interval": "5",
        "approvals_enabled": True,
        "chat_store": {
            "روبیکا": {
                "chats": ["گروه همگام"],
                "selected": ["گروه همگام"],
                "sched": {
                    "on": True,
                    "week": [[{"chat": "گروه همگام", "from": "08:00", "to": "09:00"}], [], [], [], [], [], []]
                }
            }
        },
        "group_rules": {"گروه همگام": {"include": "حاضر", "exclude": "غایب"}}
    }
    pushed = client.put("/api/v1/sync/desktop", headers=headers, json={"payload": snapshot})
    assert pushed.status_code == 200
    pulled = client.get("/api/v1/sync/desktop", headers=headers)
    assert pulled.status_code == 200
    result = pulled.json()
    assert "گروه همگام" in result["payload"]["chat_store"]["روبیکا"]["chats"]
    assert result["groups"] == 1
    assert result["schedules"] == 1

def test_backup_restore_remaps_group_foreign_keys():
    account = register("backup@example.com")
    headers = {"Authorization": f"Bearer {account.json()['access_token']}"}
    group = client.post("/api/v1/groups", headers=headers, json={"name":"گروه نسخه پشتیبان","platform":"روبیکا"}).json()
    group_id = group["id"]
    client.post("/api/v1/polls", headers=headers, json={"title":"نظرسنجی آزمایشی","group_id":group_id,"options":["بله","خیر"]})
    client.post("/api/v1/schedules", headers=headers, json={"title":"برنامه آزمایشی","group_id":group_id,"day_of_week":1,"start_time":"08:00","end_time":"09:00"})
    client.post("/api/v1/rules", headers=headers, json={"title":"قانون گروه","group_id":group_id,"include_keywords":["حاضر"],"exclude_keywords":["غایب"]})
    backup = client.get("/api/v1/backup/export", headers=headers).json()
    assert backup["groups"][0]["source_id"] == group_id
    restored = client.post("/api/v1/backup/import", headers=headers, json=backup)
    assert restored.status_code == 200
    groups = client.get("/api/v1/groups", headers=headers).json()
    new_group = next(row for row in groups if row["id"] != group_id and row["name"] == "گروه نسخه پشتیبان")
    for resource in ("polls", "schedules", "rules"):
        rows = client.get(f"/api/v1/{resource}", headers=headers).json()
        assert any(row.get("group_id") == new_group["id"] for row in rows)
