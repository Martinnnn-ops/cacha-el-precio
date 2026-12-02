"""La identidad canónica debe coincidir entre tiendas."""

from scraper.domain.product_identity import canonical_key


def test_ignora_marca_genero_color_y_talla_del_nombre():
    assert (
        canonical_key(
            "Converse",
            "Zapatilla Converse Chuck Taylor Mujer Negra talla 38",
        )
        == "converse:chuck-taylor"
    )


def test_conserva_los_tokens_del_modelo_en_orden_estable():
    assert canonical_key("Nike", "Air Max 90") == "nike:90-air-max"
    assert canonical_key("Nike", "Air Max 90") == canonical_key("Nike", "90 Max Air")


def test_el_mismo_modelo_con_palabras_de_uso_y_color_da_la_misma_clave():
    """Casos reales del 30-11-2026 que antes quedaban en productos distintos."""
    assert canonical_key("Puma", "Flexfocus Lite Modern Zapatilla Running Mujer Negro") == (
        canonical_key("Puma", "Puma Zapatillas FlexFocus Lite Modern")
    )
    assert canonical_key("Puma", "Zapatilla Urbana  Mujer Rebound V6 Wns") == (
        canonical_key("Puma", "Puma Zapatillas Rebound V6")
    )


def test_low_y_jr_siguen_separando_modelos():
    assert canonical_key("Puma", "Rebound V6 Low") != canonical_key("Puma", "Rebound V6")
    assert canonical_key("Puma", "Carina 3.0 Jr") != canonical_key("Puma", "Carina 3.0")
