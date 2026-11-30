"""
Parser de marathon.cl (Salesforce Commerce Cloud).

La mecanica esta en ParserJsonLd. Particularidades de esta tienda
(medidas el 30-11-2026):

  - El JSON-LD trae nombre, sku, precio FINAL (el de oferta) y
    "availability", pero la marca viene como un codigo interno
    ("M001" = Nike, "M002" = adidas...). Con ese codigo la clave
    canonica quedaria "m001:..." y nunca se emparejaria con la misma
    zapatilla en otra tienda, que es justo para lo que se suma Marathon.
    La marca real se saca de la URL (/marcas/nike/...) o, si la ficha
    no esta bajo /marcas/, del comienzo del nombre ("Nike Zapatillas...").
  - Las tallas no estan en el JSON-LD: van en los botones del selector
    (data-attr-value). El primero de esos valores es el codigo de color
    del fabricante ("IB2998-004"), no una talla, y se descarta. Las
    agotadas siguen en el selector, dentro de un boton con la clase
    "unselectable" (tachadas en la pagina): esas tampoco se cuentan.
    Corregido el 30-11: antes salian las 15 tallas de cada color.
"""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

from scraper.domain.product import Product
from scraper.scrapers.base.jsonld_parser import ParserJsonLd

# "M001", "M028": el codigo interno que Marathon pone como marca.
_CODIGO_MARCA = re.compile(r"^M\d{3}$", re.I)
_MARCA_EN_URL = re.compile(r"/marcas/([^/]+)/")

# Como se escriben las marcas que Marathon vende y comparte con otras
# tiendas. Ordenadas de mas larga a mas corta al buscar en el nombre,
# para que "New Balance" gane a un hipotetico "New".
_MARCAS = {
    "nike": "Nike",
    "adidas": "adidas",
    "puma": "Puma",
    "new balance": "New Balance",
    "asics": "Asics",
    "reebok": "Reebok",
    "saucony": "Saucony",
    "brooks": "Brooks",
    "under armour": "Under Armour",
    "skechers": "Skechers",
    "converse": "Converse",
    "vans": "Vans",
    "fila": "Fila",
    "mizuno": "Mizuno",
    "hoka": "Hoka",
    "columbia": "Columbia",
    "the north face": "The North Face",
    "eddie bauer": "Eddie Bauer",
    "mckinley": "McKinley",
    "jack wolfskin": "Jack Wolfskin",
    "on": "On",
    "aquaswim": "Aquaswim",
    "energetics": "Energetics",
    "babolat": "Babolat",
}

# Una talla de calzado (6, 6.5, 42) o de ropa (S, XL). Lo demas en el
# selector (el codigo de color) no es talla.
_TALLA = re.compile(r"^(\d{1,2}([.,]5)?|XXS|XS|S|M|L|XL|XXL|XXXL|2XL|3XL)$", re.I)


class MarathonParser(ParserJsonLd):
    STORE = "marathon"

    def parse_product(self, html: str, url: str | None = None) -> Product | None:
        # Marathon no publica og:url. Sin URL la base descarta la ficha, asi
        # que se usa la canonica de la pagina cuando no viene de afuera.
        if url is None:
            canonica = BeautifulSoup(html, "html.parser").find("link", rel="canonical")
            href = canonica.get("href") if canonica else None
            url = href if isinstance(href, str) else None
        producto = super().parse_product(html, url)
        if producto is None:
            return None
        marca = self._marca_real(producto.brand, producto.product_url or url or "", producto.name)
        # La descripcion ("Zapatillas urbano hombre", "... niño") ayuda a
        # categorizar y a descartar lo infantil, como el contexto de H&M.
        return producto.model_copy(
            update={"brand": marca, "taxonomy_context": producto.description or None}
        )

    def _completar(self, sopa: BeautifulSoup, html: str) -> dict[str, Any]:
        tallas: list[str] = []
        for boton in sopa.select("[data-attr-value]"):
            texto = str(boton.get("data-attr-value") or "").strip()
            if not _TALLA.match(texto) or texto in tallas:
                continue
            if self._agotada(boton):
                continue
            tallas.append(texto)
        return {"size": tallas} if tallas else {}

    @staticmethod
    def _agotada(boton: Any) -> bool:
        """La talla esta tachada: su boton contenedor lleva "unselectable"."""
        for ancestro in boton.parents:
            clases = ancestro.get("class") or []
            if "size-attribute" in clases:
                return "unselectable" in clases
        return False

    @staticmethod
    def _marca_real(marca: str, url: str, nombre: str) -> str:
        if marca and not _CODIGO_MARCA.match(marca):
            return marca
        en_url = _MARCA_EN_URL.search(url)
        if en_url:
            slug = en_url.group(1).replace("_", " ").replace("-", " ").lower()
            if slug != "otras marcas":
                return _MARCAS.get(slug, slug.title())
        nombre_min = nombre.lower()
        for clave in sorted(_MARCAS, key=len, reverse=True):
            if nombre_min.startswith(clave + " "):
                return _MARCAS[clave]
        # Sin marca reconocible: mejor el codigo que inventar una. El
        # producto queda sin pareja, que es lo que pasaba antes.
        return marca
