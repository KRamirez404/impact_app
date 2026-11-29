from datetime import datetime
from io import BytesIO
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.datastructures import FileStorage

from models import ARCHIVO, CAMPAÑA, NOTIFICACION_EMAIL, SOPORTE, USUARIO, db
from services.audit_service import registrar
from services.file_service import is_allowed_file

support_panel_bp = Blueprint("support_panel_bp", __name__, url_prefix="/api/support")


def _require_support_user():
    user_id = int(get_jwt_identity())
    user = USUARIO.query.get_or_404(user_id)
    if user.rol != "soporte":
        return None, (jsonify({"error": "Acceso denegado"}), 403)
    return user, None


def _documento_evidencia_valido(campaign, support_id):
    support = SOPORTE.query.filter(
        SOPORTE.id_soporte == support_id,
        SOPORTE.id_campania == campaign.id_campania,
        SOPORTE.tipo.in_(
            ("documento_oficial", "certificado_institucional")
        ),
    ).first()
    if support is None or not isinstance(support.url_o_ruta, str):
        return None
    if not support.url_o_ruta.startswith("/uploads/"):
        return None
    filename = support.url_o_ruta.removeprefix("/uploads/")
    if not filename or Path(filename).name != filename or filename.startswith("."):
        return None
    if ARCHIVO.query.filter_by(
        ruta=support.url_o_ruta,
        id_usuario=campaign.id_creador,
    ).first() is None:
        return None
    root = Path(current_app.root_path, current_app.config["UPLOAD_FOLDER"]).resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return None
    try:
        content = path.read_bytes()
    except OSError:
        return None
    file = FileStorage(stream=BytesIO(content), filename=filename)
    return support if is_allowed_file(file) else None


@support_panel_bp.get("/summary")
@jwt_required()
def support_summary():
    _, error = _require_support_user()
    if error:
        return error

    pending = CAMPAÑA.query.filter_by(estado="en_verificacion", eliminada=False).count()
    approved = CAMPAÑA.query.filter_by(estado="activa", eliminada=False).count()
    rejected = CAMPAÑA.query.filter_by(estado="pausada", eliminada=False).count()
    deleted = CAMPAÑA.query.filter_by(eliminada=True).count()
    return (
        jsonify(
            {
                "pendientes": pending,
                "aprobadas": approved,
                "rechazadas": rejected,
                "eliminadas": deleted,
            }
        ),
        200,
    )


@support_panel_bp.get("/users")
@jwt_required()
def list_support_users():
    _, error = _require_support_user()
    if error:
        return error
    users = USUARIO.query.order_by(USUARIO.fecha_registro.desc()).all()
    return jsonify([user.to_dict() for user in users]), 200


def _set_user_status(user_id: int, estado: str):
    support_user, error = _require_support_user()
    if error:
        return error
    user = USUARIO.query.get_or_404(user_id)
    if user.id_usuario == support_user.id_usuario or user.rol == "soporte":
        return jsonify({"error": "No se puede bloquear o desbloquear una cuenta de soporte"}), 400
    if user.estado == estado:
        return jsonify({"error": "La cuenta ya tiene ese estado"}), 400
    user.estado = estado
    user.token_version = (user.token_version or 0) + 1
    db.session.commit()
    data = request.get_json(silent=True) or {}
    motivo = (data.get("motivo") or "").strip()
    detalle_motivo = f": {motivo}" if motivo else ""
    accion = "USUARIO_BLOQUEADO" if estado == "bloqueado" else "USUARIO_DESBLOQUEADO"
    registrar(
        id_usuario=support_user.id_usuario,
        accion=accion,
        descripcion=f"Usuario {user.correo} {estado} por soporte{detalle_motivo}",
        entidad="USUARIO",
        id_entidad=user.id_usuario,
        direccion_ip=request.remote_addr,
    )
    return jsonify(user.to_dict()), 200


@support_panel_bp.post("/users/<int:user_id>/block")
@jwt_required()
def block_user(user_id: int):
    return _set_user_status(user_id, "bloqueado")


@support_panel_bp.post("/users/<int:user_id>/unblock")
@jwt_required()
def unblock_user(user_id: int):
    return _set_user_status(user_id, "activo")


@support_panel_bp.get("/campaigns")
@jwt_required()
def list_support_campaigns():
    _, error = _require_support_user()
    if error:
        return error

    estado = request.args.get("estado")
    if estado == "rechazada":
        estado = "pausada"

    query = CAMPAÑA.query
    if estado:
        query = query.filter(CAMPAÑA.estado == estado)

    campaigns = query.order_by(CAMPAÑA.id_campania.desc()).all()
    payload = []
    for campaign in campaigns:
        data = campaign.to_dict(include_relations=True)
        data["soportes"] = [support.to_dict() for support in campaign.soportes]
        payload.append(data)
    return jsonify(payload), 200


@support_panel_bp.post("/campaigns/<int:campaign_id>/approve")
@jwt_required()
def approve_campaign(campaign_id: int):
    user, error = _require_support_user()
    if error:
        return error

    campaign = CAMPAÑA.query.get_or_404(campaign_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Debe enviar un objeto JSON válido"}), 400
    note = (data.get("nota_revision") or data.get("nota") or "").strip()

    if campaign.eliminada:
        return jsonify({"error": "La campaña está eliminada"}), 400

    support_id = data.get("id_soporte_verificado")
    reviewed_support = None
    if campaign.tipo_ayuda_requerida == "economica":
        if data.get("confirmar_revision_manual") is not True:
            return jsonify({"error": "Soporte debe confirmar la revisión manual del documento"}), 400
        if type(support_id) is not int or support_id <= 0:
            return jsonify({"error": "Debe seleccionar el documento de identidad revisado"}), 400
        reviewed_support = _documento_evidencia_valido(campaign, support_id)
        if reviewed_support is None:
            return jsonify({"error": "El documento seleccionado no es una evidencia cargada y válida"}), 400

    campaign.estado = "activa"
    campaign.nota_revision = note or None
    campaign.fecha_revision = datetime.utcnow()
    campaign.id_auditor = user.id_usuario
    for support in campaign.soportes:
        support.validado = True
    audit_description = f"Campaña '{campaign.titulo}' aprobada por soporte"
    if reviewed_support is not None:
        audit_description += (
            f"; id_soporte_verificado={reviewed_support.id_soporte}; "
            "documento revisado manualmente; el sistema no autentica automáticamente "
            "la validez oficial del documento"
        )
    registrar(
        id_usuario=user.id_usuario,
        accion="CAMPAÑA_APROBADA",
        descripcion=audit_description,
        entidad="CAMPAÑA",
        id_entidad=campaign.id_campania,
        direccion_ip=request.remote_addr,
        confirmar=False,
    )
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({"error": "No fue posible registrar la aprobación"}), 503
    return jsonify(campaign.to_dict(include_relations=True)), 200


@support_panel_bp.post("/campaigns/<int:campaign_id>/reject")
@jwt_required()
def reject_campaign(campaign_id: int):
    user, error = _require_support_user()
    if error:
        return error

    data = request.get_json(silent=True) or {}
    note = (data.get("nota_revision") or data.get("nota") or "").strip()
    if not note:
        return jsonify({"error": "La nota de rechazo es requerida"}), 400

    campaign = CAMPAÑA.query.get_or_404(campaign_id)
    if campaign.eliminada:
        return jsonify({"error": "La campaña está eliminada"}), 400
    campaign.estado = "pausada"
    campaign.nota_revision = note
    campaign.fecha_revision = datetime.utcnow()
    campaign.id_auditor = user.id_usuario
    for support in campaign.soportes:
        support.validado = False

    registrar(
        id_usuario=user.id_usuario,
        accion="CAMPAÑA_RECHAZADA",
        descripcion=f"Campaña '{campaign.titulo}' rechazada: {note}",
        entidad="CAMPAÑA",
        id_entidad=campaign.id_campania,
        direccion_ip=request.remote_addr,
        confirmar=False,
    )
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({"error": "No fue posible registrar el rechazo"}), 503
    return jsonify(campaign.to_dict(include_relations=True)), 200


@support_panel_bp.post("/campaigns/<int:campaign_id>/invalidate")
@jwt_required()
def invalidate_campaign(campaign_id: int):
    user, error = _require_support_user()
    if error:
        return error

    campaign = CAMPAÑA.query.get_or_404(campaign_id)
    if campaign.eliminada:
        return jsonify({"error": "La campaña ya está invalidada"}), 400

    data = request.get_json(silent=True) or {}
    motivo = (
        data.get("motivo") or data.get("motivo_eliminacion") or data.get("nota") or ""
    ).strip()

    campaign.eliminada = True
    campaign.motivo_eliminacion = motivo or None
    campaign.fecha_eliminacion = datetime.utcnow()
    campaign.id_eliminador = user.id_usuario
    for support in campaign.soportes:
        support.validado = False
    registrar(
        id_usuario=user.id_usuario,
        accion="CAMPAÑA_INVALIDADA",
        descripcion=f"Campaña '{campaign.titulo}' invalidada (borrado lógico)",
        entidad="CAMPAÑA",
        id_entidad=campaign.id_campania,
        direccion_ip=request.remote_addr,
        confirmar=False,
    )
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({"error": "No fue posible registrar la invalidación"}), 503
    return jsonify(campaign.to_dict(include_relations=True)), 200


@support_panel_bp.post("/campaigns/<int:campaign_id>/delete")
@jwt_required()
def delete_campaign(campaign_id: int):
    user, error = _require_support_user()
    if error:
        return error

    campaign = CAMPAÑA.query.get_or_404(campaign_id)
    if campaign.eliminada:
        return jsonify({"error": "La campaña ya está eliminada"}), 400

    data = request.get_json(silent=True) or {}
    motivo = (
        data.get("motivo") or data.get("motivo_eliminacion") or data.get("nota") or ""
    ).strip()

    campaign.eliminada = True
    campaign.motivo_eliminacion = motivo or None
    campaign.fecha_eliminacion = datetime.utcnow()
    campaign.id_eliminador = user.id_usuario
    registrar(
        id_usuario=user.id_usuario,
        accion="CAMPAÑA_ELIMINADA",
        descripcion=f"Campaña '{campaign.titulo}' eliminada (borrado lógico)",
        entidad="CAMPAÑA",
        id_entidad=campaign.id_campania,
        direccion_ip=request.remote_addr,
        confirmar=False,
    )
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({"error": "No fue posible registrar la eliminación"}), 503
    return jsonify(campaign.to_dict(include_relations=True)), 200


@support_panel_bp.get("/notifications")
@jwt_required()
def support_notifications():
    _, error = _require_support_user()
    if error:
        return error

    estado = request.args.get("estado")
    if estado is not None and estado not in ("pendiente", "enviado", "fallido"):
        return jsonify({"error": "Estado de notificación inválido"}), 400
    try:
        limit = int(request.args.get("limit", 50))
    except (TypeError, ValueError):
        return jsonify({"error": "limit debe ser un entero"}), 400
    limit = max(1, min(limit, 200))

    query = NOTIFICACION_EMAIL.query
    if estado:
        query = query.filter(NOTIFICACION_EMAIL.estado == estado)
    total = query.count()
    items = (
        query.order_by(NOTIFICACION_EMAIL.creado_en.desc())
        .limit(limit)
        .all()
    )
    return (
        jsonify(
            {
                "total": total,
                "items": [item.to_dict() for item in items],
            }
        ),
        200,
    )


@support_panel_bp.post("/campaigns/<int:campaign_id>/restore")
@jwt_required()
def restore_campaign(campaign_id: int):
    user, error = _require_support_user()
    if error:
        return error

    campaign = CAMPAÑA.query.get_or_404(campaign_id)
    if not campaign.eliminada:
        return jsonify({"error": "La campaña no está eliminada"}), 400

    campaign.eliminada = False
    campaign.motivo_eliminacion = None
    campaign.fecha_eliminacion = None
    campaign.id_eliminador = None
    registrar(
        id_usuario=user.id_usuario,
        accion="CAMPAÑA_RESTAURADA",
        descripcion=f"Campaña '{campaign.titulo}' restaurada",
        entidad="CAMPAÑA",
        id_entidad=campaign.id_campania,
        direccion_ip=request.remote_addr,
        confirmar=False,
    )
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({"error": "No fue posible registrar la restauración"}), 503
    return jsonify(campaign.to_dict(include_relations=True)), 200
