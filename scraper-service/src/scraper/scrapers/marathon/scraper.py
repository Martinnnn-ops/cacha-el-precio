# src/scraper/scrapers/marathon/scraper.py
"""Scraper de marathon.cl. La mecanica esta en ScraperHttp."""

from __future__ import annotations

import re

from scraper.scrapers.base.scraper_http import ClienteHttp, ScraperHttp
from scraper.scrapers.marathon.parser import MarathonParser


class MarathonScraper(ScraperHttp):
    STORE = "marathon"

    # Las fichas terminan en "/<codigo de color>/<sku numerico>.html"; el
    # sitemap de productos solo trae fichas, pero el filtro deja fuera
    # cualquier pagina de categoria que se cuele.
    FILTRO_URL = re.compile(r"^https://www\.marathon\.cl/.+/\d{8,}\.html$", re.I)

    def __init__(
        self,
        http: ClienteHttp,
        parser: MarathonParser | None = None,
        *,
        delay: float = 1.0,
        reintentos: int = 3,
    ) -> None:
        super().__init__(http, parser or MarathonParser(), delay=delay, reintentos=reintentos)
