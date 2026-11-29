from app import app, seed_database
from models import CIUDAD, db


def test_city_catalog_includes_all_divipola_municipalities_and_is_idempotent(client):
    response = client.get("/api/cities")

    assert response.status_code == 200
    cities = response.get_json()
    assert len(cities) == 1103
    assert any(
        city["nombre"] == "Inírida" and city["departamento"] == "Guainía"
        for city in cities
    )

    with app.app_context():
        seed_database()
        assert db.session.query(CIUDAD).count() == 1103


def test_city_catalog_upgrades_existing_ten_city_seed_without_changing_ids(client):
    with app.app_context():
        bogota = CIUDAD.query.filter_by(nombre="Bogotá").one()
        bogota_id = bogota.id_ciudad
        CIUDAD.query.filter(CIUDAD.id_ciudad > 10).delete(synchronize_session=False)
        bogota.departamento = "Cundinamarca"
        db.session.commit()

        seed_database()

        assert db.session.query(CIUDAD).count() == 1103
        assert db.session.get(CIUDAD, bogota_id).departamento == "Bogotá, D.C."
