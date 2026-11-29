from datetime import datetime, timedelta
from hashlib import sha256
from urllib.parse import parse_qs, urlparse

from app import app
from conftest import get_token, register_user
from models import USUARIO, db
from services import notification_service
from services.auth_service import verify_password


def test_password_reset_request_is_generic_and_emails_single_use_link(
    client, monkeypatch,
):
    correo = "recuperacion@test.co"
    register_user(client, correo=correo)
    enviados = []
    monkeypatch.setattr(
        notification_service,
        "registrar_y_enviar",
        lambda *args, **kwargs: enviados.append((args, kwargs)),
    )

    response = client.post("/api/auth/password-reset", json={"correo": correo})
    unknown = client.post(
        "/api/auth/password-reset", json={"correo": "inexistente@test.co"}
    )

    assert response.status_code == unknown.status_code == 202
    assert response.get_json() == unknown.get_json()
    assert len(enviados) == 1
    args, _ = enviados[0]
    assert args[0] == "recuperar_contrasena"
    enlace = args[2]["enlace"]
    token = parse_qs(urlparse(enlace).query)["token"][0]
    _, texto, cuerpo_html = notification_service.construir(
        "recuperar_contrasena", args[2]
    )
    assert enlace in texto
    assert f'href="{enlace}"' in cuerpo_html
    with app.app_context():
        user = USUARIO.query.filter_by(correo=correo).one()
        assert user.password_reset_token_hash == sha256(token.encode()).hexdigest()
        assert user.password_reset_token_hash != token
        assert datetime.utcnow() < user.password_reset_token_expira <= datetime.utcnow() + timedelta(minutes=31)


def test_password_reset_page_and_confirmation_change_password_and_revoke_sessions(
    client, monkeypatch,
):
    correo = "restablecer@test.co"
    register_user(client, correo=correo)
    old_token = get_token(client, correo)
    sent = {}
    monkeypatch.setattr(
        notification_service,
        "registrar_y_enviar",
        lambda tipo, destinatario, contexto, *_args, **_kwargs: sent.update(contexto),
    )
    client.post("/api/auth/password-reset", json={"correo": correo})
    token = parse_qs(urlparse(sent["enlace"]).query)["token"][0]

    page = client.get("/api/auth/password-reset", query_string={"token": token})
    response = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "token": token,
            "contrasena": "NuevaClave123",
            "confirmar_contrasena": "NuevaClave123",
        },
    )

    assert page.status_code == 200
    assert b"Restablecer contrase" in page.data
    assert page.headers["Cache-Control"] == "no-store"
    assert page.headers["Referrer-Policy"] == "no-referrer"
    assert response.status_code == 200
    assert client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {old_token}"}
    ).status_code == 401
    assert client.post(
        "/api/auth/login",
        json={"correo": correo, "contrasena": "NuevaClave123"},
    ).status_code == 200
    replay = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "token": token,
            "contrasena": "OtraClave123",
            "confirmar_contrasena": "OtraClave123",
        },
    )
    assert replay.status_code == 400
    with app.app_context():
        user = USUARIO.query.filter_by(correo=correo).one()
        assert verify_password("NuevaClave123", user.contraseña_hash)
        assert user.password_reset_token_hash is None
        assert user.password_reset_token_expira is None


def test_password_reset_rejects_expired_token_and_mismatched_passwords(
    client, monkeypatch,
):
    correo = "expirada@test.co"
    register_user(client, correo=correo)
    sent = {}
    monkeypatch.setattr(
        notification_service,
        "registrar_y_enviar",
        lambda tipo, destinatario, contexto, *_args, **_kwargs: sent.update(contexto),
    )
    client.post("/api/auth/password-reset", json={"correo": correo})
    token = parse_qs(urlparse(sent["enlace"]).query)["token"][0]
    with app.app_context():
        user = USUARIO.query.filter_by(correo=correo).one()
        user.password_reset_token_expira = datetime.utcnow() - timedelta(seconds=1)
        db.session.commit()

    page = client.get("/api/auth/password-reset", query_string={"token": token})
    expired = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "token": token,
            "contrasena": "NuevaClave123",
            "confirmar_contrasena": "NuevaClave123",
        },
    )
    assert page.status_code == 400
    assert expired.status_code == 400

    client.post("/api/auth/password-reset", json={"correo": correo})
    token = parse_qs(urlparse(sent["enlace"]).query)["token"][0]
    mismatch = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "token": token,
            "contrasena": "NuevaClave123",
            "confirmar_contrasena": "NoCoincide123",
        },
    )
    assert mismatch.status_code == 400
