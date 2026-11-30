# src/scraper/scrapers/skechers/scraper.py
"""Scraper de skechers.cl. La mecanica esta en ScraperHttp."""

from __future__ import annotations

import re

from scraper.scrapers.base.scraper_http import ClienteHttp, ScraperHttp
from scraper.scrapers.skechers.parser import SkechersParser


class SkechersScraper(ScraperHttp):
    STORE = "skechers"

    # Ficha: ".../<estilo>_<color>.html" (124836_BBK.html).
    FILTRO_URL = re.compile(r"^https://www\.skechers\.cl/.+/\w+_\w+\.html$", re.I)

    def __init__(
        self,
        http: ClienteHttp,
        parser: SkechersParser | None = None,
        *,
        delay: float = 1.0,
        reintentos: int = 3,
    ) -> None:
        super().__init__(http, parser or SkechersParser(), delay=delay, reintentos=reintentos)
