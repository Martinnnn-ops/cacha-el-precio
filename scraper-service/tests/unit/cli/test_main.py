# tests/unit/cli/test_main.py
"""
Comportamiento del CLI cuando la base no esta disponible.

Importa en un job por cron: si la base se cae, el log debe decir que
pasa y que hacer, no escupir una traza de psycopg de quince lineas. Y
los comandos que no tocan la base tienen que seguir funcionando.
"""

import pytest

from scraper.config.settings import get_settings
from scraper.main import main


@pytest.fixture
def sin_base(monkeypatch):
    """Apunta a un puerto donde no hay nadie escuchando."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://x:x@127.0.0.1:59999/nada")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_tiendas_funciona_sin_base(sin_base, capsys):
    assert main(["tiendas"]) == 0
    salida = capsys.readouterr().out
    for t in (
        "falabella",
        "paris",
        "ripley",
        "hites",
        "hym",
        "lapolar",
        "sparta",
        "converse",
        "marathon",
    ):
        assert t in salida


def test_tiendas_dice_cual_tiene_sitemap(sin_base, capsys):
    main(["tiendas"])
    lineas = {
        linea.split("\t")[0]: linea
        for linea in capsys.readouterr().out.splitlines()
        if "\t" in linea
    }
    assert "fuente automatica disponible" in lineas["falabella"]
    assert "URLs autorizadas" in lineas["converse"]


def test_barrer_sin_base_sale_con_codigo_3(sin_base, caplog):
    """
    Codigo 3 y no una excepcion: asi el timer de systemd marca el fallo
    y el log queda legible.
    """
    with pytest.raises(SystemExit) as e:
        main(["barrer", "paris", "--url", "https://ejemplo.cl/x"])
    assert e.value.code == 3
    mensajes = " ".join(r.getMessage() for r in caplog.records)
    assert "no se pudo conectar" in mensajes
    assert "docker compose up -d db" in mensajes  # dice como arreglarlo


def test_tienda_sin_sitemap_no_revienta(sin_base):
    """Converse no tiene sitemap: debe avisar, no lanzar excepcion."""
    assert main(["descubrir", "converse"]) == 2


def test_falabella_descubre_listados_en_lugar_de_fichas(sin_base, capsys):
    assert main(["descubrir", "falabella", "--limite", "100"]) == 0
    urls = capsys.readouterr().out.splitlines()
    categorias = [u for u in urls if "/category/" in u]
    assert categorias and categorias[1].endswith("?page=2")


def test_falabella_busca_primero_los_modelos_ancla(sin_base, capsys):
    assert main(["descubrir", "falabella", "--limite", "2"]) == 0
    urls = capsys.readouterr().out.splitlines()
    assert urls == [
        "https://www.falabella.com/falabella-cl/search?Ntt=adidas+grand+court",
        "https://www.falabella.com/falabella-cl/search?Ntt=adidas+vl+court",
    ]


def test_ripley_filtra_el_sitemap_antes_de_descargar_fichas(monkeypatch):
    """
    El sitemap de Ripley mezcla rubros (30-11-2026). Solo deben quedar las
    fichas que parecen ropa, sin gastar un pedido en la consola o el horno.
    """
    import scraper.main as cli

    mezcla = [
        "https://simple.ripley.cl/control-ps5-dualsense-sony-blanco-2000380632868p",
        "https://simple.ripley.cl/zapatillas-hombre-adidas-running-negro-duramo-rc2-2000406409689",
        "https://simple.ripley.cl/horno-electrico-thomas-th-62i-2000379431212p",
        "https://simple.ripley.cl/polera-mujer-nike-sportswear-2000400000000p",
    ]
    monkeypatch.setattr(cli, "leer_sitemap", lambda url, http, max_urls: mezcla)

    urls = cli.descubrir_urls(get_settings(), "ripley", 10, http=None)

    assert urls == [mezcla[1], mezcla[3]]


def test_las_fichas_de_un_modelo_ancla_van_primero_sin_perder_ninguna():
    from scraper.main import primero_las_anclas

    urls = [
        "https://paris.cl/polera-basica-hombre-123.html",
        "https://paris.cl/zapatilla-puma-carina-mujer-456.html",
        "https://paris.cl/poleron-canguro-789.html",
        "https://paris.cl/zapatillas-urbanas-new-balance-515-negra-111.html",
    ]
    anclas = [("puma", "carina"), ("new balance", "515")]

    assert primero_las_anclas(urls, anclas) == [urls[1], urls[3], urls[0], urls[2]]


def test_un_modelo_numerico_no_calza_dentro_de_un_sku():
    """ "515" es New Balance 515, no el pedazo de un SKU como 2000515990."""
    from scraper.main import primero_las_anclas

    urls = ["https://simple.ripley.cl/polera-negra-2000515990p"]
    assert primero_las_anclas(urls, [("new balance", "515")]) == urls


def test_las_anclas_separan_marca_y_modelo(monkeypatch):
    monkeypatch.setenv("MODELOS_ANCLA", "New Balance 515, nike  air force 1,samba")
    get_settings.cache_clear()
    try:
        assert get_settings().anclas == [
            ("new balance", "515"),
            ("nike", "air force 1"),
            ("", "samba"),
        ]
    finally:
        get_settings.cache_clear()


def test_una_tienda_sin_filtro_lee_el_sitemap_entero_antes_de_ordenar(monkeypatch):
    """
    Antes leia solo las primeras `limite` URLs y recien ahi ponia las anclas
    primero: un GO Walk al final del sitemap de Skechers nunca entraba.
    """
    import scraper.main as cli

    pedidas = {}

    def leer(url, http, max_urls):
        pedidas["max"] = max_urls
        return [f"https://www.skechers.cl/x/otra-{i}/1_A.html" for i in range(50)] + [
            "https://www.skechers.cl/x/zapatillas-go-walk-flex/2_B.html"
        ]

    monkeypatch.setattr(cli, "leer_sitemap", leer)

    urls = cli.descubrir_urls(get_settings(), "skechers", 1, http=None)

    assert pedidas["max"] >= 1000
    assert urls == ["https://www.skechers.cl/x/zapatillas-go-walk-flex/2_B.html"]
