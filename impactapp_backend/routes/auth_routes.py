import hashlib
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, render_template_string, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy.exc import IntegrityError

from models import USUARIO, db
from services.audit_service import registrar
from services import notification_service
from services.rate_limit import client_ip, enforce, too_many_requests
from services.auth_service import (
    PRIVACY_POLICY,
    anonymize_user,
    cambiar_rol,
    login_user,
    register_user,
    update_user_profile,
    hash_password,
    validate_email,
    validate_password,
)

auth_bp = Blueprint("auth_bp", __name__, url_prefix="/api/auth")


def _json_object():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Debe enviar un objeto JSON válido")
    return data


@auth_bp.get("/privacy-policy")
def privacy_policy():
    return jsonify(PRIVACY_POLICY), 200


@auth_bp.post("/register")
def register():
    retry_after = enforce(
        f"register:{client_ip()}",
        "RATE_LIMIT_REGISTER_ATTEMPTS",
        "RATE_LIMIT_REGISTER_WINDOW",
    )
    if retry_after:
        return too_many_requests(retry_after)
    try:
        data = _json_object()
        user = register_user(data)
        registrar(
            id_usuario=user.id_usuario,
            accion="REGISTRO",
            descripcion=f"Nuevo usuario registrado con rol '{user.rol}'",
            entidad="USUARIO",
            id_entidad=user.id_usuario,
            direccion_ip=request.remote_addr,
        )
        notification_service.registrar_y_enviar(
            "bienvenida", user.correo, {"nombre": user.nombre},
            f"usuario:{user.id_usuario}:bienvenida",
        )
        return jsonify({"message": "Usuario registrado", "user": user.to_dict()}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "No se pudo registrar el usuario con estos datos"}), 400


@auth_bp.post("/login")
def login():
    try:
        data = _json_object()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    correo = data.get("correo")
    contrasena = data.get("contrasena")
    if not isinstance(correo, str) or not isinstance(contrasena, str) or not correo.strip() or not contrasena:
        return jsonify({"error": "Correo y contraseña son requeridos"}), 400
    if len(correo) > 150 or len(contrasena.encode("utf-8")) > 72:
        return jsonify({"error": "Las credenciales superan la longitud permitida"}), 400

    normalized_email = correo.strip().lower()
    retry_after = enforce(
        f"login:{client_ip()}:{normalized_email}",
        "RATE_LIMIT_LOGIN_ATTEMPTS",
        "RATE_LIMIT_LOGIN_WINDOW",
    )
    if not retry_after:
        retry_after = enforce(
            f"login-ip:{client_ip()}",
            "RATE_LIMIT_LOGIN_IP_ATTEMPTS",
            "RATE_LIMIT_LOGIN_WINDOW",
        )
    if retry_after:
        return too_many_requests(retry_after)

    try:
        token, user = login_user(correo, contrasena)
        registrar(
            id_usuario=user.id_usuario,
            accion="LOGIN",
            descripcion="Inicio de sesión exitoso",
            entidad="USUARIO",
            id_entidad=user.id_usuario,
            direccion_ip=request.remote_addr,
        )
        return jsonify({"access_token": token, "user": user.to_dict()}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 401


@auth_bp.post("/password-reset")
def request_password_reset():
    retry_after = enforce(
        f"password-reset:{client_ip()}",
        "RATE_LIMIT_PASSWORD_RESET_ATTEMPTS",
        "RATE_LIMIT_PASSWORD_RESET_WINDOW",
    )
    if retry_after:
        return too_many_requests(retry_after)
    try:
        correo = validate_email(_json_object().get("correo"))
    except ValueError:
        return jsonify(
            {
                "message": (
                    "Si el correo está registrado, recibirás un enlace para "
                    "restablecer tu contraseña."
                )
            }
        ), 202

    user = USUARIO.query.filter_by(correo=correo, estado="activo").first()
    if user:
        token = secrets.token_urlsafe(32)
        user.password_reset_token_hash = hashlib.sha256(token.encode()).hexdigest()
        user.password_reset_token_expira = datetime.utcnow() + timedelta(minutes=30)
        db.session.commit()
        base_url = current_app.config.get("APP_PUBLIC_URL") or request.url_root.rstrip(
            "/"
        )
        enlace = f"{base_url}/api/auth/password-reset?token={token}"
        notification_service.registrar_y_enviar(
            "recuperar_contrasena",
            user.correo,
            {"nombre": user.nombre, "enlace": enlace},
            f"usuario:{user.id_usuario}:restablecer:{user.password_reset_token_hash[:16]}",
            id_usuario=user.id_usuario,
        )
    return jsonify(
        {
            "message": (
                "Si el correo está registrado, recibirás un enlace para "
                "restablecer tu contraseña."
            )
        }
    ), 202


@auth_bp.get("/password-reset")
def password_reset_page():
    token = request.args.get("token", "")
    user = _usuario_con_token_reset(token)
    if user is None:
        response = current_app.response_class(
            render_template_string(
                "<!doctype html><html lang='es'><meta charset='utf-8'>"
                "<title>Enlace inválido</title><h1>Enlace inválido o vencido</h1>"
                "<p>Solicita un nuevo enlace desde ImpactApp.</p></html>"
            ),
            status=400,
            mimetype="text/html",
        )
    else:
        response = current_app.response_class(
            render_template_string(
                """<!doctype html><html lang="es"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Restablecer contraseña</title>
        <body style="font-family:Arial,sans-serif;max-width:420px;margin:48px auto;padding:16px">
        <h1>Restablecer contraseña</h1>
        <p>Elige una contraseña de al menos 8 caracteres, con una mayúscula y un número.</p>
        <form id="reset-form">
          <input type="hidden" name="token" value="{{ token }}">
          <label>Nueva contraseña <input name="contrasena" type="password" required minlength="8"></label><br><br>
          <label>Confirma la contraseña <input name="confirmar_contrasena" type="password" required minlength="8"></label><br><br>
          <button type="submit">Guardar contraseña</button>
        </form><p id="resultado" role="status"></p>
        <script>
        document.getElementById('reset-form').addEventListener('submit', async (event) => {
          event.preventDefault();
          const data = Object.fromEntries(new FormData(event.target));
          const response = await fetch('/api/auth/password-reset/confirm', {
            method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
          });
          const body = await response.json();
          document.getElementById('resultado').textContent = body.message || body.error;
          if (response.ok) event.target.remove();
        });
        </script></body></html>""",
                token=token,
            ),
            mimetype="text/html",
        )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _usuario_con_token_reset(token):
    if not isinstance(token, str) or not token or len(token) > 200:
        return None
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    user = USUARIO.query.filter_by(password_reset_token_hash=token_hash).first()
    if (
        user is None
        or user.estado != "activo"
        or user.password_reset_token_expira is None
        or user.password_reset_token_expira <= datetime.utcnow()
    ):
        return None
    return user


@auth_bp.post("/password-reset/confirm")
def confirm_password_reset():
    try:
        data = _json_object()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    token = data.get("token")
    user = _usuario_con_token_reset(token)
    if user is None:
        return jsonify(
            {"error": "El enlace es inválido o venció. Solicita uno nuevo."}
        ), 400
    contrasena = data.get("contrasena")
    if not validate_password(contrasena):
        return jsonify(
            {
                "error": (
                    "La contraseña debe tener al menos 8 caracteres, "
                    "una mayúscula y un número."
                )
            }
        ), 400
    if data.get("confirmar_contrasena") != contrasena:
        return jsonify({"error": "Las contraseñas no coinciden."}), 400
    user.contraseña_hash = hash_password(contrasena)
    user.password_reset_token_hash = None
    user.password_reset_token_expira = None
    user.token_version = int(user.token_version or 0) + 1
    db.session.commit()
    return jsonify({"message": "Contraseña restablecida. Ya puedes iniciar sesión."}), 200


@auth_bp.get("/me")
@jwt_required()
def me():
    user_id = int(get_jwt_identity())
    user = USUARIO.query.get_or_404(user_id)
    return jsonify(user.to_dict()), 200


@auth_bp.put("/me")
@jwt_required()
def update_me():
    user_id = int(get_jwt_identity())
    user = USUARIO.query.get_or_404(user_id)
    try:
        data = _json_object()
        update_user_profile(user, data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "No se pudo actualizar el perfil con estos datos"}), 400
    return jsonify(user.to_dict()), 200


@auth_bp.put("/role")
@jwt_required()
def update_role():
    user_id = int(get_jwt_identity())
    user = USUARIO.query.get_or_404(user_id)
    if user.estado != "activo":
        return jsonify({"error": "La cuenta no está activa"}), 403
    try:
        data = _json_object()
        rol_anterior = user.rol
        cambiar_rol(user, data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if user.rol != rol_anterior:
        registrar(
            id_usuario=user.id_usuario,
            accion="CAMBIO_ROL",
            descripcion=f"Rol cambiado de '{rol_anterior}' a '{user.rol}'",
            entidad="USUARIO",
            id_entidad=user.id_usuario,
            direccion_ip=request.remote_addr,
        )
    return jsonify(user.to_dict()), 200


@auth_bp.delete("/me")
@jwt_required()
def delete_me():
    user_id = int(get_jwt_identity())
    user = USUARIO.query.get_or_404(user_id)

    anonymize_user(user)

    return jsonify({"message": "Tus datos personales fueron suprimidos/anonimizados"}), 200
