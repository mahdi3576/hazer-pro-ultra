import os
os.environ["DATABASE_URL"] = "sqlite:///./test_hazer.db"
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-tests"

from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, engine

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
client = TestClient(app)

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
