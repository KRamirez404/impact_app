from models import AUDITORIA, db

ACCIONES_CRITICAS = {
    "CAMPAÑA_CREADA",
    "CAMPAÑA_APROBADA",
    "CAMPAÑA_RECHAZADA",
    "CAMPAÑA_INVALIDADA",
    "CAMPAÑA_ELIMINADA",
    "CAMPAÑA_RESTAURADA",
    "CAMBIO_CUENTA_RECAUDO",
}


def registrar(
    *,
    id_usuario: int | None = None,
    accion: str,
    descripcion: str | None = None,
    entidad: str | None = None,
    id_entidad: int | None = None,
    direccion_ip: str | None = None,
    confirmar: bool = True,
) -> AUDITORIA:
    if accion in ACCIONES_CRITICAS and (id_usuario is None or not direccion_ip):
        raise ValueError("Los eventos críticos requieren actor e IP")
    registro = AUDITORIA(
        id_usuario=id_usuario,
        accion=accion,
        descripcion=descripcion,
        entidad=entidad,
        id_entidad=id_entidad,
        direccion_ip=direccion_ip,
    )
    db.session.add(registro)
    if confirmar:
        db.session.commit()
    return registro
