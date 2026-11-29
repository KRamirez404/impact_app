from io import BytesIO

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app import app
from conftest import get_support_token, get_token, register_user
from models import AUDITORIA, CAMPAÑA, db
from test_uploads import PDF


def _campaign(client):
    email = "audit-campaign@test.co"
    register_user(client, rol="organizador", correo=email)
    token = get_token(client, email)
    response = client.post(
        "/api/campaigns",
        json={
            "titulo": "Campaña auditable",
            "descripcion": "Prueba transaccional",
            "id_ciudad": 1,
            "id_categoria": 1,
            "tipo_ayuda_requerida": "economica",
            "meta_monetaria": 1000,
            "fecha_fin": "2030-12-31",
            "cuenta_recaudo": "CTA-ANTERIOR-1234",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    return response.get_json()["id_campania"], token


def test_audit_events_are_immutable(client):
    register_user(client, correo="audit-immutable@test.co")
    with app.app_context():
        row = AUDITORIA.query.first()
        assert row is not None
        original = row.descripcion

        row.descripcion = "alterado"
        with pytest.raises(ValueError, match="inmutables"):
            db.session.commit()
        db.session.rollback()

        row = db.session.get(AUDITORIA, row.id_auditoria)
        with pytest.raises(ValueError, match="inmutables"):
            db.session.delete(row)
            db.session.commit()
        db.session.rollback()

        assert db.session.get(AUDITORIA, row.id_auditoria).descripcion == original


def test_campaign_account_change_audit_is_atomic_and_redacts_account_numbers(
    client,
):
    campaign_id, organizer_token = _campaign(client)

    response = client.put(
        f"/api/campaigns/{campaign_id}",
        json={"cuenta_recaudo": "CTA-NUEVA-9876"},
        headers={"Authorization": f"Bearer {organizer_token}"},
    )

    assert response.status_code == 200
    with app.app_context():
        audit = AUDITORIA.query.filter_by(
            accion="CAMBIO_CUENTA_RECAUDO", id_entidad=campaign_id
        ).one()
        assert audit.id_usuario is not None
        assert audit.fecha is not None
        assert audit.direccion_ip
        assert "CTA-ANTERIOR-1234" not in audit.descripcion
        assert "CTA-NUEVA-9876" not in audit.descripcion


def test_campaign_account_change_rolls_back_without_audit_when_commit_fails(
    client, monkeypatch,
):
    campaign_id, organizer_token = _campaign(client)

    def fail_commit():
        raise SQLAlchemyError("fallo de commit simulado")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    response = client.put(
        f"/api/campaigns/{campaign_id}",
        json={"cuenta_recaudo": "CTA-NUEVA-9876"},
        headers={"Authorization": f"Bearer {organizer_token}"},
    )

    assert response.status_code == 503
    with app.app_context():
        db.session.rollback()
        campaign = db.session.get(CAMPAÑA, campaign_id)
        assert campaign.cuenta_recaudo == "CTA-ANTERIOR-1234"
        assert AUDITORIA.query.filter_by(
            accion="CAMBIO_CUENTA_RECAUDO", id_entidad=campaign_id
        ).count() == 0


def test_campaign_approval_rolls_back_without_audit_when_commit_fails(
    client, monkeypatch, tmp_path,
):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    campaign_id, organizer_token = _campaign(client)
    document = client.post(
        "/api/supports",
        data={
            "id_campania": campaign_id,
            "tipo": "documento_oficial",
            "file": (BytesIO(PDF), "identidad.pdf", "application/pdf"),
        },
        headers={"Authorization": f"Bearer {organizer_token}"},
    )
    assert document.status_code == 201
    support_token = get_support_token(client)

    def fail_commit():
        raise SQLAlchemyError("fallo de commit simulado")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    response = client.post(
        f"/api/support/campaigns/{campaign_id}/approve",
        json={
            "id_soporte_verificado": document.get_json()["id_soporte"],
            "confirmar_revision_manual": True,
        },
        headers={"Authorization": f"Bearer {support_token}"},
    )

    assert response.status_code == 503
    with app.app_context():
        db.session.rollback()
        assert db.session.get(CAMPAÑA, campaign_id).estado == "en_verificacion"
        assert AUDITORIA.query.filter_by(
            accion="CAMPAÑA_APROBADA", id_entidad=campaign_id
        ).count() == 0


def test_non_support_cannot_record_campaign_approval(client):
    campaign_id, _ = _campaign(client)
    register_user(client, correo="not-support@test.co")
    token = get_token(client, "not-support@test.co")

    response = client.post(
        f"/api/support/campaigns/{campaign_id}/approve",
        json={"confirmar_revision_manual": True},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    with app.app_context():
        assert AUDITORIA.query.filter_by(
            accion="CAMPAÑA_APROBADA", id_entidad=campaign_id
        ).count() == 0
