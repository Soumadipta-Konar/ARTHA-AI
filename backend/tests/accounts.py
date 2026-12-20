"""Sign in through the real login endpoint with isolated test credentials."""

import secrets

from app.api.routes.auth import Credentials, create_account


def sign_in(client, db, role="developer"):
    data = dict(username="user-" + secrets.token_hex(6), password=secrets.token_urlsafe(24))
    create_account(db, Credentials(**data), role=role)
    db.commit()
    response = client.post("/api/auth/login", json=data)
    assert response.status_code == 200
    client.headers["Authorization"] = "Bearer " + response.json()["token"]
