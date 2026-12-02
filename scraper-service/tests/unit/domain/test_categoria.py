"""La categoria sale del nombre del producto, no del maquetado."""

from scraper.domain.categoria import (
    FALLBACK,
    categoria_de,
    clasificacion_de,
    estilo_de,
)
from scraper.domain.product import Product


def prod(nombre):
    return Product(
        external_id="X",
        store="paris",
        name=nombre,
        brand="",
        price=100,
        product_url="https://paris.cl/x",
    )


def test_estilo_por_palabras():
    # Cuando el texto da señal, esa manda por sobre el defecto de la categoria.
    casos = {
        "Camisa oxford manga larga": "Formal",
        "Blazer entallado de lino": "Formal",
        "Pantalon de vestir recto": "Formal",
        "Jeans slim tiro medio": "Casual",
        "Chaleco acolchado sin mangas": "Casual",
        "Zapatillas deportivas con camara de aire": "Deportivo",
        "Calza running Mujer": "Deportivo",
    }
    for nombre, esperado in casos.items():
        assert estilo_de(prod(nombre)) == esperado, nombre


def test_estilo_por_defecto_de_la_categoria():
    # Sin palabra de estilo en el texto, cae al estilo tipico de la categoria.
    casos = {
        "Zapato Chelsea": "Formal",
        "Vestido midi": "Formal",
        "Polera lisa": "Casual",
        "Gorro de lana": "Casual",
    }
    for nombre, esperado in casos.items():
        assert estilo_de(prod(nombre)) == esperado, nombre


def test_clasifica_desde_el_nombre():
    casos = {
        "Poleron CK Institutional Blanco": "Polerones",
        "Zapatilla Urbana Go Walk Hombre": "Zapatillas",
        "Camisa Hombre Silver Ridge": "Camisas",
        "Pijama Mujer 8542": "Pijamas",
        "Pantalon Chino Slim": "Pantalones",
        "Botin Chelsea Cuero": "Botas",
        "Sandalia Mujer Talon": "Sandalias",
        "Bikini deportivo": "Trajes de baño",
        "Cinturón de cuero": "Accesorios",
        "Gorro tejido unisex": "Gorros",
        "Calcetines deportivos": "Calcetines",
        "Short denim mujer": "Shorts",
        "Boxer algodón hombre": "Ropa interior masculina",
        "Calzón encaje mujer": "Ropa interior femenina",
    }
    for nombre, esperada in casos.items():
        assert categoria_de(prod(nombre)) == esperada, nombre


def test_sin_match_usa_fallback():
    assert categoria_de(prod("Gato Loco Tapiz")) == FALLBACK


def test_running_no_convierte_una_polera_en_zapatilla():
    assert categoria_de(prod("Polera Running Dri-fit Hombre")) == "Poleras"


def test_clasificacion_separa_tipo_zona_y_genero():
    casos = {
        "Gorro lana mujer": ("Gorros", "Cabeza", "Mujer"),
        "Polera básica unisex": ("Poleras", "Torso", "Unisex"),
        "Polerón hombre": ("Polerones", "Torso", "Hombre"),
        "Calcetines hombre": ("Calcetines", "Pies", "Hombre"),
        "Calzón encaje mujer": ("Ropa interior femenina", "Piernas", "Mujer"),
        "Boxer algodón hombre": ("Ropa interior masculina", "Piernas", "Hombre"),
    }

    for nombre, esperado in casos.items():
        clasificacion = clasificacion_de(prod(nombre))
        assert (
            clasificacion.categoria,
            clasificacion.zona_corporal,
            clasificacion.genero,
        ) == esperado


def test_clasificacion_distingue_capas_en_la_misma_zona():
    casos = {
        "Polera básica mujer": ("Torso", "Base"),
        "Polerón con capucha mujer": ("Torso", "Intermedia"),
        "Calcetines deportivos": ("Pies", "Calcetería"),
        "Zapatillas urbanas": ("Pies", "Calzado"),
        "Boxer algodón hombre": ("Piernas", "Ropa interior"),
        "Pantalón chino hombre": ("Piernas", "Inferior"),
    }

    for nombre, esperado in casos.items():
        clasificacion = clasificacion_de(prod(nombre))
        assert (clasificacion.zona_corporal, clasificacion.capa) == esperado


def test_genero_del_titulo_gana_a_una_descripcion_generica():
    producto = prod("Gorro lana mujer").model_copy(
        update={"description": "Accesorio de estilo unisex"}
    )

    assert clasificacion_de(producto).genero == "Mujer"


def test_slip_ins_es_calzado_y_no_ropa_interior():
    # «Slip-Ins» es una línea de zapatillas de Skechers; «slip» solo es un
    # calzoncillo cuando el nombre no dice que es calzado (1-12-2026).
    c = clasificacion_de(prod("Zapatillas Mujer Slip-Ins GO Walk Flex Grand Entry"))
    assert (c.categoria, c.zona_corporal, c.capa, c.genero) == (
        "Zapatillas",
        "Pies",
        "Calzado",
        "Mujer",
    )
    assert categoria_de(prod("Pack 5 Slip Algodón Hombre")) == "Ropa interior masculina"
