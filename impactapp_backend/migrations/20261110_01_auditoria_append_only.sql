BEGIN;

CREATE FUNCTION impedir_mutacion_auditoria() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'Los registros de auditoría son inmutables';
END;
$$;

CREATE TRIGGER trg_auditoria_append_only
BEFORE UPDATE OR DELETE ON "AUDITORIA"
FOR EACH ROW EXECUTE FUNCTION impedir_mutacion_auditoria();

CREATE TRIGGER trg_auditoria_no_truncate
BEFORE TRUNCATE ON "AUDITORIA"
FOR EACH STATEMENT EXECUTE FUNCTION impedir_mutacion_auditoria();

COMMIT;
