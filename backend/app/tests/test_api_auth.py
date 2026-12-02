from app.tests.conftest import make_user


def test_register_login_me_logout(client):
    h = make_user(client)
    me = client.get("/api/auth/me", headers=h).json()
    assert me["email"] == "ana@example.com" and "password" not in str(me)
    assert client.post("/api/auth/logout", headers=h).status_code == 204


def test_duplicate_email_and_weak_password(client):
    make_user(client)
    r = client.post("/api/auth/register", json={"email": "ANA@example.com", "password": "Senha1234", "full_name": "Outra"})
    assert r.status_code == 409
    for pw in ("curta1", "somenteletras", "12345678"):
        r = client.post("/api/auth/register", json={"email": "b@example.com", "password": pw, "full_name": "Bia"})
        assert r.status_code == 422


def test_wrong_credentials_generic_message_and_rate_limit(client):
    make_user(client)
    for _ in range(5):
        r = client.post("/api/auth/login", json={"email": "ana@example.com", "password": "errada123"})
        assert r.status_code == 401 and r.json()["detail"] == "E-mail ou senha inválidos."
    r = client.post("/api/auth/login", json={"email": "ana@example.com", "password": "Senha1234"})
    assert r.status_code == 429
    r = client.post("/api/auth/login", json={"email": "naoexiste@example.com", "password": "qualquer1"})
    assert r.status_code == 401


def test_protected_routes_need_valid_token(client):
    for path in ("/api/datasets", "/api/analytics/dashboard", "/api/reports", "/api/history", "/api/ai/status"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer lixo"}).status_code == 401


def test_password_change_and_profile(client):
    h = make_user(client)
    assert client.patch("/api/users/me", headers=h, json={"full_name": "Ana Maria"}).json()["full_name"] == "Ana Maria"
    r = client.post("/api/users/me/password", headers=h, json={"current_password": "errada", "new_password": "Nova12345"})
    assert r.status_code == 400
    r = client.post("/api/users/me/password", headers=h, json={"current_password": "Senha1234", "new_password": "Nova12345"})
    assert r.status_code == 204
    assert client.post("/api/auth/login", json={"email": "ana@example.com", "password": "Nova12345"}).status_code == 200


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
