


def test_register(client):
    response = client.post(
        "/auth/register",
        json={"email": "amad@example.com", "password": "secret123"},
    )
    assert response.status_code == 201
    user = response.json()
    assert user["email"] == "amad@example.com"
    assert "id" in user
    assert "hashed_password" not in user
    

def test_login(client):
    client.post(
        "/auth/register",
        json={"email": "amad@example.com", "password": "secret123"},
    )
    response = client.post(
        "/auth/login",
        data={"username": "amad@example.com", "password": "secret123"},
    )
    assert response.status_code == 200
    token = response.json()
    assert token["token_type"] == "bearer"
    assert token["access_token"]


def test_login_wrong_password(client):
    client.post(
        "/auth/register",
        json={"email": "amad@example.com", "password": "secret123"},
    )
    response = client.post(
        "/auth/login",
        data={"username": "amad@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Incorrect email or password"}