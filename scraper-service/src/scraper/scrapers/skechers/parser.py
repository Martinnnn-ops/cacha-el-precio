"""
Parser de skechers.cl, la tienda oficial de la marca (30-11-2026).

Sirve para comparar el precio de la marca contra el de los retailers: Paris
vende 14 GO Walk. La tienda NO publica JSON-LD (es un front React sobre
Salesforce), asi que los datos salen de otras partes:

  - nombre e imagen: Open Graph (og:title, og:image);
  - precio: el texto accesible "precio actual $38.990". La ficha renderizada
    en el servidor trae solo el precio de ESTE producto, sin carrusel de
    recomendados (medido: las dos apariciones son el mismo precio);
  - SKU: el ultimo tramo de la URL ("124836_BBK" = estilo + color);
  - marca: siempre Skechers.

⚠️ og:url apunta a un dominio interno de Salesforce
(latam-prod-cl.sfdc-...exp-delivery.com): el enlace se arma con
www.skechers.cl y el mismo camino, para que la oferta lleve a la tienda.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from scraper.domain.product import Product
from scraper.scrapers.base.jsonld_parser import ParserJsonLd

_PRECIO_ACTUAL = re.compile(r'aria-label="precio actual \$\s?([\d\.]+)"')
_BASE = "https://www.skechers.cl"


class SkechersParser(ParserJsonLd):
    STORE = "skechers"
    MARCA_POR_DEFECTO = "Skechers"

    def parse_product(self, html: str, url: str | None = None) -> Product | None:
        producto = super().parse_product(html, url)
        if producto is None:
            return None
        enlace = self._enlace_publico(url or producto.product_url)
        sku = enlace.rstrip("/").rsplit("/", 1)[-1].removesuffix(".html")
        return producto.model_copy(update={"product_url": enlace, "external_id": sku})

    def _completar(self, sopa: BeautifulSoup, html: str) -> dict[str, Any]:
        precio = _PRECIO_ACTUAL.search(html)
        if precio is None:
            return {}
        return {
            "brand": "Skechers",
            "offers": {
                "price": int(precio.group(1).replace(".", "")),
                "priceCurrency": "CLP",
                "availability": "https://schema.org/InStock",
            },
        }

    @staticmethod
    def _enlace_publico(url: str) -> str:
        """El mismo camino, en el dominio publico de la tienda."""
        partes = urlsplit(url)
        return f"{_BASE}{partes.path}" if partes.path else url
