import uuid
from io import BytesIO

from app import app
from conftest import get_support_token, get_token, register_user
from models import db
from test_uploads import PDF


def _new_email(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.co"


def _campaign_payload(tipo="economica"):
    return {
        "titulo": "Campaña verificación",
        "descripcion": "Descripción",
        "id_ciudad": 1,
        "id_categoria": 1,
        "tipo_ayuda_requerida": tipo,
        "meta_monetaria": 500000,
        "cuenta_recaudo": "AAA000",
        "fecha_fin": "2030-01-01",
    }


def _create_economic_campaign(client):
    correo = _new_email("org")
    registered = register_user(client, rol="organizador", correo=correo)
    user_id = registered.get_json()["user"]["id_usuario"]
    org_token = get_token(client, correo)
    resp = client.post(
        "/api/campaigns", json=_campaign_payload(),
        headers={"Authorization": f"Bearer {org_token}"},
    )
    campaign_id = resp.get_json()["id_campania"]
    return correo, org_token, campaign_id


def test_privacy_policy_endpoint(client):
    resp = client.get("/api/auth/privacy-policy")
    assert resp.status_code == 200
    body = resp.get_json()
    assert "titulo" in body
    assert "Ley 1581" in body["norma"]


def test_delete_me_anonymizes_account(client):
    correo = _new_email("del")
    register_user(client, rol="donante", correo=correo)
    token = get_token(client, correo)

    resp = client.delete("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 401

    login = client.post("/api/auth/login", json={"correo": correo, "contrasena": "Passw0rd!"})
    assert login.status_code == 401


def test_delete_me_clears_social_identifiers_and_preserves_consent_history(client):
    from models import USUARIO

    correo = _new_email("del_social")
    registered = register_user(client, rol="organizador", correo=correo)
    user_id = registered.get_json()["user"]["id_usuario"]
    token = get_token(client, correo)
    client.put(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "instagram_url": "https://instagram.com/identificador",
            "facebook_url": "https://facebook.com/identificador",
            "tiktok_url": "https://tiktok.com/@identificador",
            "redes_sociales": {"sitio_web": "https://identificador.example"},
        },
    )

    response = client.delete("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    with client.application.app_context():
        user = db.session.get(USUARIO, user_id)
        assert user is not None
        assert user.instagram_url is None
        assert user.facebook_url is None
        assert user.tiktok_url is None
        assert user.redes_sociales == {}
        assert user.acepta_tratamiento is True
        assert user.fecha_aceptacion is not None


def test_approve_economic_campaign_requires_document(client, monkeypatch, tmp_path):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    _, org_token, campaign_id = _create_economic_campaign(client)
    admin_token = get_support_token(client)

    resp = client.post(
        f"/api/support/campaigns/{campaign_id}/approve",
        json={"nota": "aprobada"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 400
    assert "documento" in resp.get_json()["error"].lower()

    support = client.post(
        "/api/supports",
        data={
            "id_campania": campaign_id,
            "tipo": "documento_oficial",
            "descripcion": "Documento oficial del organizador",
            "file": (BytesIO(PDF), "identidad.pdf", "application/pdf"),
        },
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert support.status_code == 201

    resp = client.post(
        f"/api/support/campaigns/{campaign_id}/approve",
        json={
            "nota": "Documento revisado manualmente",
            "id_soporte_verificado": support.get_json()["id_soporte"],
            "confirmar_revision_manual": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["estado"] == "activa"
    from models import AUDITORIA
    with app.app_context():
        audit = AUDITORIA.query.filter_by(accion="CAMPAÑA_APROBADA", id_entidad=campaign_id).one()
        assert audit.id_usuario is not None
        assert audit.direccion_ip
        assert "id_soporte_verificado" in audit.descripcion
        assert "no autentica automáticamente" in audit.descripcion.lower()


def test_approve_economic_campaign_rejects_url_without_uploaded_evidence(client):
    _, org_token, campaign_id = _create_economic_campaign(client)
    admin_token = get_support_token(client)
    support = client.post(
        "/api/supports",
        data={
            "id_campania": campaign_id,
            "tipo": "documento_oficial",
            "url_o_ruta": "https://ejemplo.org/identidad.pdf",
        },
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert support.status_code == 201

    response = client.post(
        f"/api/support/campaigns/{campaign_id}/approve",
        json={
            "id_soporte_verificado": support.get_json()["id_soporte"],
            "confirmar_revision_manual": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert response.status_code == 400
    assert "evidencia" in response.get_json()["error"].lower()
    from models import AUDITORIA, CAMPAÑA
    with app.app_context():
        campaign = db.session.get(CAMPAÑA, campaign_id)
        assert campaign.estado == "en_verificacion"
        assert AUDITORIA.query.filter_by(accion="CAMPAÑA_APROBADA", id_entidad=campaign_id).count() == 0


def test_approve_economic_campaign_requires_explicit_manual_review(client, monkeypatch, tmp_path):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    _, org_token, campaign_id = _create_economic_campaign(client)
    admin_token = get_support_token(client)
    support = client.post(
        "/api/supports",
        data={
            "id_campania": campaign_id,
            "tipo": "documento_oficial",
            "file": (BytesIO(PDF), "identidad.pdf", "application/pdf"),
        },
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert support.status_code == 201

    response = client.post(
        f"/api/support/campaigns/{campaign_id}/approve",
        json={"id_soporte_verificado": support.get_json()["id_soporte"]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert response.status_code == 400
    from models import AUDITORIA, CAMPAÑA
    with app.app_context():
        assert db.session.get(CAMPAÑA, campaign_id).estado == "en_verificacion"
        assert AUDITORIA.query.filter_by(accion="CAMPAÑA_APROBADA", id_entidad=campaign_id).count() == 0


def test_approve_non_economic_campaign_does_not_require_identity_document(client):
    correo = _new_email("org")
    register_user(client, rol="organizador", correo=correo)
    org_token = get_token(client, correo)
    resp = client.post(
        "/api/campaigns", json=_campaign_payload("alimentos"),
        headers={"Authorization": f"Bearer {org_token}"},
    )
    campaign_id = resp.get_json()["id_campania"]
    admin_token = get_support_token(client)

    resp = client.post(
        f"/api/support/campaigns/{campaign_id}/approve",
        json={"nota": "Campaña no económica"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["estado"] == "activa"


def test_bank_account_locked_after_approval(client, monkeypatch, tmp_path):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    correo, org_token, campaign_id = _create_economic_campaign(client)
    admin_token = get_support_token(client)
    support = client.post(
        "/api/supports",
        data={
            "id_campania": campaign_id,
            "tipo": "documento_oficial",
            "file": (BytesIO(PDF), "identidad.pdf", "application/pdf"),
        },
        headers={"Authorization": f"Bearer {org_token}"},
    )
    client.post(
        f"/api/support/campaigns/{campaign_id}/approve",
        json={
            "nota": "ok",
            "id_soporte_verificado": support.get_json()["id_soporte"],
            "confirmar_revision_manual": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    resp = client.put(
        f"/api/campaigns/{campaign_id}",
        json={"cuenta_recaudo": "NEW999"},
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert resp.status_code == 400

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {get_token(client, correo)}"})
    assert me.status_code == 200


def test_audit_log_created_on_register_login_donation(client):
    from app import app
    from models import AUDITORIA, db

    correo = _new_email("aud")
    register_user(client, rol="donante", correo=correo)
    token = get_token(client, correo)

    client.post(
        "/api/donations",
        json={"id_campania": 1, "tipo": "alimentos", "monto_estimado": 100},
        headers={"Authorization": f"Bearer {token}"},
    )

    with app.app_context():
        acciones = {row.accion for row in AUDITORIA.query.all()}
    assert "REGISTRO" in acciones
    assert "LOGIN" in acciones
    assert "DONACION" in acciones


def test_donation_checksum_detects_tampering(client):
    correo = _new_email("chk")
    register_user(client, rol="donante", correo=correo)
    token = get_token(client, correo)

    resp = client.post(
        "/api/donations",
        json={"id_campania": 1, "tipo": "alimentos", "monto_estimado": 500},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    donation_id = resp.get_json()["id_donacion"]
    assert resp.get_json()["checksum"] is not None

    from app import app
    from models import DONACION, db

    with app.app_context():
        row = DONACION.query.get(donation_id)
        row.monto_estimado = row.monto_estimado + 1
        db.session.commit()

    listing = client.get("/api/donations/campaign/1").get_json()
    item = next(d for d in listing if d["id_donacion"] == donation_id)
    assert item["integridad"] is False


def _create_campaign(client, tipo="alimentos"):
    correo = _new_email("org")
    register_user(client, rol="organizador", correo=correo)
    org_token = get_token(client, correo)
    resp = client.post(
        "/api/campaigns", json=_campaign_payload(tipo),
        headers={"Authorization": f"Bearer {org_token}"},
    )
    return org_token, resp.get_json()["id_campania"]


def test_support_soft_delete_and_restore_campaign(client):
    org_token, campaign_id = _create_campaign(client)
    admin_token = get_support_token(client)

    from app import app
    from models import CAMPAÑA, db

    with app.app_context():
        campaign = db.session.get(CAMPAÑA, campaign_id)
        campaign.estado = "activa"
        db.session.commit()

    public = client.get("/api/campaigns").get_json()
    assert any(c["id_campania"] == campaign_id for c in public)

    resp = client.post(
        f"/api/support/campaigns/{campaign_id}/delete",
        json={"motivo": "Información fraudulenta"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["eliminada"] is True

    public = client.get("/api/campaigns").get_json()
    assert not any(c["id_campania"] == campaign_id for c in public)

    detail = client.get(f"/api/campaigns/{campaign_id}")
    assert detail.status_code == 404

    support_list = client.get(
        "/api/support/campaigns",
        headers={"Authorization": f"Bearer {admin_token}"},
    ).get_json()
    item = next(c for c in support_list if c["id_campania"] == campaign_id)
    assert item["eliminada"] is True
    assert item["motivo_eliminacion"] == "Información fraudulenta"

    mine = client.get(
        "/api/campaigns/mine",
        headers={"Authorization": f"Bearer {org_token}"},
    ).get_json()
    assert not any(c["id_campania"] == campaign_id for c in mine)

    resp = client.post(
        f"/api/support/campaigns/{campaign_id}/restore",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["eliminada"] is False

    public = client.get("/api/campaigns").get_json()
    assert any(c["id_campania"] == campaign_id for c in public)


def test_support_invalidate_campaign_hides_it(client):
    _, campaign_id = _create_campaign(client)
    admin_token = get_support_token(client)

    resp = client.post(
        f"/api/support/campaigns/{campaign_id}/invalidate",
        json={"motivo": "Documentos inválidos"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["eliminada"] is True

    public = client.get("/api/campaigns").get_json()
    assert not any(c["id_campania"] == campaign_id for c in public)


def test_non_support_cannot_delete_campaign(client):
    org_token, campaign_id = _create_campaign(client)
    resp = client.post(
        f"/api/support/campaigns/{campaign_id}/delete",
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert resp.status_code == 403
