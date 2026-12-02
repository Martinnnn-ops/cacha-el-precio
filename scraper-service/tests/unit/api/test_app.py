# tests/unit/api/test_app.py
"""
Pruebas de la API con el cliente de prueba de FastAPI: sin levantar
servidor y sin red, porque el repositorio por defecto es el de memoria.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from scraper.api.app import _repo, app
from scraper.domain.product import Product


@pytest.fixture
def cliente() -> TestClient:
    return TestClient(app)


@pytest.fixture
def producto_guardado():
    p = Product(
        external_id="A1",
        store="converse",
        name="Zapatilla",
        brand="Converse",
        price=79990,
        product_url="https://www.converse.cl/a1",
    )
    _repo.guardar(p)
    # Un segundo precio, mas tarde: es lo que pasa en un barrido real.
    _repo.guardar(
        p.model_copy(
            update={
                "price": 59990,
                "scraped_at": datetime.now(UTC) + timedelta(hours=1),
            }
        )
    )
    return p


def test_health(cliente):
    r = cliente.get("/health")
    assert r.status_code == 200
    d = r.json()
    assert d["estado"] == "ok"
    assert "converse" in d["tiendas"] and "falabella" in d["tiendas"]


def test_tiendas_indica_cual_tiene_sitemap(cliente):
    d = cliente.get("/tiendas").json()
    por_nombre = {t["tienda"]: t for t in d}
    assert por_nombre["falabella"]["sitemap"]  # Falabella publica sitemap
    assert por_nombre["converse"]["sitemap"] is None  # Converse no
    assert por_nombre["falabella"]["modo"] == "listados"
    assert por_nombre["converse"]["modo"] == "urls_autorizadas"


def test_producto_y_su_historial(cliente, producto_guardado):
    r = cliente.get("/productos/converse/A1")
    assert r.status_code == 200
    assert r.json()["price"] == 59990  # el ultimo precio visto

    h = cliente.get("/productos/converse/A1/historial").json()
    assert [o["price"] for o in h] == [59990, 79990]  # mas reciente primero


def test_producto_inexistente_da_404(cliente):
    assert cliente.get("/productos/converse/NO-EXISTE").status_code == 404


def test_scrape_de_tienda_desconocida_da_404(cliente):
    assert cliente.post("/scrape/nike").status_code == 404


def test_scrape_sin_sitemap_da_400(cliente):
    """
    Converse no publica sitemap utilizable, asi que la API lo dice en
    vez de fallar de forma opaca.
    """
    r = cliente.post("/scrape/converse")
    assert r.status_code == 400
    assert "autorizada" in r.json()["detail"]


def test_status_sin_barridos_da_404(cliente):
    assert cliente.get("/scrape/falabella/status").status_code == 404


def test_un_barrido_queda_registrado_con_su_correlation_id(cliente, monkeypatch):
    """La linea de tiempo del panel parte de aca (PLAN-EFT §3, paso 4)."""
    from types import SimpleNamespace

    import scraper.api.app as api

    resultado = SimpleNamespace(
        guardados=2,
        cambios_de_precio=1,
        sincronizados=2,
        productos_descartados=0,
        urls_fallidas=[],
        errores_guardado=[],
        errores_sync=[],
        errores_imagen=[],
        sin_producto=[],
        urls_pedidas=2,
        imagenes_procesadas=0,
        segundos=1.23,
        resumen=lambda: "[paris] 2/2",
    )
    monkeypatch.setattr(api, "sitemap_de", lambda cfg, t: "https://tienda.test/sitemap.xml")
    monkeypatch.setattr(api, "descubrir_urls", lambda cfg, t, limite, http: ["u1", "u2"])
    monkeypatch.setattr(api._servicio, "ejecutar", lambda t, urls: resultado)
    monkeypatch.setattr(api._servicio, "tiendas", lambda: ["paris"])

    cid = cliente.post("/scrape/paris?limite=2").json()["correlationId"]

    assert cid.startswith("barrido-paris-")
    registro = cliente.get(f"/barridos/{cid}").json()
    assert registro["estado"] == "ok"
    assert registro["guardados"] == 2
    assert registro["enviados"] == 2
    assert cliente.get("/barridos").json()[0]["correlationId"] == cid


def test_un_barrido_desconocido_da_404(cliente):
    assert cliente.get("/barridos/barrido-nada").status_code == 404


def _resultado_falso():
    from types import SimpleNamespace

    return SimpleNamespace(
        guardados=1,
        cambios_de_precio=0,
        sincronizados=1,
        productos_descartados=0,
        urls_fallidas=[],
        errores_guardado=[],
        errores_sync=[],
        errores_imagen=[],
        sin_producto=[],
        urls_pedidas=1,
        imagenes_procesadas=0,
        segundos=0.0,
        resumen=lambda: "ok",
    )


def test_dos_tiendas_distintas_barren_al_mismo_tiempo(monkeypatch):
    """
    Antes un solo candado ponia TODAS las tiendas en fila (30-11-2026). Si
    siguieran en fila, la segunda nunca llegaria a la barrera y la primera
    se quedaria esperando hasta el timeout.
    """
    import threading

    from scraper.api import app as api

    barrera = threading.Barrier(2, timeout=5)

    def ejecutar(tienda, urls):
        barrera.wait()  # solo pasa si las dos estan adentro a la vez
        return _resultado_falso()

    monkeypatch.setattr(api._servicio, "ejecutar", ejecutar)
    registros = [{"correlationId": "a"}, {"correlationId": "b"}]
    monkeypatch.setattr(api, "_registro_barrido", lambda cid: registros[0 if cid == "a" else 1])

    hilos = [
        threading.Thread(target=api._barrer_con_id, args=("paris", ["u"], "a")),
        threading.Thread(target=api._barrer_con_id, args=("hites", ["u"], "b")),
    ]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(10)

    assert [r["estado"] for r in registros] == ["ok", "ok"]


def test_dos_barridos_de_la_misma_tienda_van_en_fila(monkeypatch):
    """Dos a la vez sobre el mismo sitio le pegarian el doble de pedidos."""
    import threading
    import time

    from scraper.api import app as api

    adentro = 0
    maximo = 0
    candado = threading.Lock()

    def ejecutar(tienda, urls):
        nonlocal adentro, maximo
        with candado:
            adentro += 1
            maximo = max(maximo, adentro)
        time.sleep(0.2)
        with candado:
            adentro -= 1
        return _resultado_falso()

    monkeypatch.setattr(api._servicio, "ejecutar", ejecutar)
    monkeypatch.setattr(api, "_registro_barrido", lambda cid: {})

    hilos = [
        threading.Thread(target=api._barrer_con_id, args=("paris", ["u"], cid))
        for cid in ("a", "b")
    ]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(10)

    assert maximo == 1
