# src/scraper/api/app.py
"""
API minima del microservicio.

Su papel es acotado a proposito: el grueso del trabajo lo hace el job
programado (el CLI). Esta API existe para tres cosas concretas que el
job no cubre:

  - /health   para que el orquestador sepa si el servicio esta vivo.
  - /tiendas  para descubrir qué tiendas se pueden scrapear.
  - /scrape   para forzar un barrido puntual sin esperar al cron,
              util cuando alguien anade una tienda o corrige un parser.
  - consultas de producto e historial, para depurar sin abrir la base.

El scrapeo NO se hace dentro de la peticion: tarda segundos o minutos
y dejaria la conexion colgada. Se lanza en segundo plano y se responde
202 Accepted.
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from threading import Lock
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query

from scraper.config.settings import get_settings
from scraper.domain.clothing import es_vestimenta
from scraper.infrastructure.http.client import HttpClient
from scraper.main import construir_repositorio, construir_servicio, descubrir_urls, sitemap_de
from scraper.observabilidad import con_correlacion, configurar_logs, id_barrido
from scraper.services.scraper_service import ScraperService

configurar_logs(get_settings().log_level)
log = logging.getLogger(__name__)

app = FastAPI(
    title="Cacha el Precio — Scraper",
    description="Microservicio de scraping. El grueso corre por cron; esto es la puerta de servicio.",  # noqa: E501
    version="0.1.0",
)

# Se construyen una vez, no por peticion: abrir la conexion a la base y
# el cliente HTTP en cada request seria un desperdicio.
_cfg = get_settings()
_repo = construir_repositorio(_cfg)
_servicio = construir_servicio(_cfg, _repo)

# Ultimo resultado por tienda, para poder consultar como fue el barrido
# que se lanzo en segundo plano.
_ultimo: dict[str, dict[str, Any]] = {}

# Un candado POR TIENDA (30-11-2026). Antes habia uno solo para todas porque
# el repositorio PostgreSQL compartia una conexion, y los barridos iban en
# fila: el ciclo tardaba la SUMA de las tiendas (~100 min con 6 tiendas y 500
# fichas). Ahora cada barrido abre su propia conexion y las tiendas corren en
# paralelo: el ciclo tarda lo de la tienda mas lenta (~25 min). Cada tienda
# sigue recibiendo un pedido por segundo, asi que para ella no cambia nada.
# Dos barridos de la MISMA tienda si van en fila: si no, le pegariamos el
# doble a ese sitio.
_locks_tienda: dict[str, Lock] = {}
_locks_guardia = Lock()


def _lock_de(tienda: str) -> Lock:
    with _locks_guardia:
        return _locks_tienda.setdefault(tienda, Lock())


@contextmanager
def _servicio_del_barrido() -> Iterator[ScraperService]:
    """
    Con PostgreSQL, un servicio con su propia conexion para este barrido.
    Sin base (pruebas, desarrollo), el servicio compartido en memoria: ahi no
    hay conexion que se pueda mezclar entre hilos.
    """
    if not _cfg.database_url:
        yield _servicio
        return
    repo = construir_repositorio(_cfg)
    try:
        yield construir_servicio(_cfg, repo)
    finally:
        repo.cerrar()


# Los ultimos barridos con su correlationId y su estado (encolado -> en curso ->
# ok / error), para la linea de tiempo del panel de admin (PLAN-EFT §3, paso 4).
# Vive en memoria a proposito: es lo que paso en esta maquina desde que arranco;
# lo que importa a largo plazo (ofertas, precios, cambios) ya queda en las bases.
_barridos: deque[dict[str, Any]] = deque(maxlen=50)


def _ahora() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _registro_barrido(correlation_id: str) -> dict[str, Any] | None:
    return next((b for b in _barridos if b["correlationId"] == correlation_id), None)


@app.get("/health", summary="Sonda de vida")
def health() -> dict[str, Any]:
    return {
        "estado": "ok",
        "entorno": _cfg.app_env,
        "persistencia": type(_repo).__name__,
        "tiendas": _servicio.tiendas(),
    }


@app.get("/tiendas", summary="Tiendas con scraper disponible")
def tiendas() -> list[dict[str, Any]]:
    return [
        {
            "tienda": t,
            "sitemap": sitemap_de(_cfg, t),
            "modo": (
                "urls_autorizadas"
                if t == "converse"
                else "listados"
                if t == "falabella"
                else "sitemap"
            ),
        }
        for t in _servicio.tiendas()
    ]


def _barrer(tienda: str, urls: list[str], correlation_id: str) -> None:
    """Se ejecuta en segundo plano; guarda el resultado para /status."""
    with con_correlacion(correlation_id):
        _barrer_con_id(tienda, urls, correlation_id)


def _barrer_con_id(tienda: str, urls: list[str], correlation_id: str) -> None:
    registro = _registro_barrido(correlation_id) or {}
    try:
        with _lock_de(tienda), _servicio_del_barrido() as servicio:
            registro.update(estado="en curso", inicio=_ahora())
            log.info("barrido de %s: empieza con %s URLs", tienda, len(urls))
            r = servicio.ejecutar(tienda, urls)
        registro.update(
            estado="ok",
            fin=_ahora(),
            guardados=r.guardados,
            cambiosDePrecio=r.cambios_de_precio,
            enviados=r.sincronizados,
            fueraDelCatalogo=r.productos_descartados,
            fallos=len(r.urls_fallidas) + len(r.errores_guardado) + len(r.errores_sync),
            segundos=round(r.segundos, 1),
        )
        log.info("barrido de %s: termina (%s)", tienda, r.resumen())
        _ultimo[tienda] = {
            "correlationId": correlation_id,
            "resumen": r.resumen(),
            "urls_pedidas": r.urls_pedidas,
            "guardados": r.guardados,
            "cambios_de_precio": r.cambios_de_precio,
            "productos_descartados": r.productos_descartados,
            "imagenes_procesadas": r.imagenes_procesadas,
            "sincronizados": r.sincronizados,
            "sin_producto": len(r.sin_producto),
            "fallos_de_descarga": len(r.urls_fallidas),
            "fallos_de_guardado": len(r.errores_guardado),
            "fallos_de_imagen": len(r.errores_imagen),
            "fallos_de_sync": len(r.errores_sync),
            "segundos": round(r.segundos, 1),
        }
    except Exception as e:
        log.exception("barrido de %s fallo", tienda)
        _ultimo[tienda] = {"correlationId": correlation_id, "error": str(e)}
        registro.update(estado="error", fin=_ahora(), error=str(e))


@app.post("/scrape/{tienda}", status_code=202, summary="Lanza un barrido en segundo plano")
def scrape(
    tienda: str,
    tareas: BackgroundTasks,
    limite: int = Query(50, ge=1, le=1000, description="maximo de paginas de la fuente"),
) -> dict[str, Any]:
    if tienda not in _servicio.tiendas():
        raise HTTPException(404, f"no hay scraper para la tienda {tienda!r}")

    url_sitemap = sitemap_de(_cfg, tienda)
    if not url_sitemap:
        raise HTTPException(
            400,
            f"la tienda {tienda!r} no tiene una fuente automatica autorizada: "
            "usa el CLI solo con URLs entregadas o aprobadas por la tienda",
        )

    http = HttpClient(timeout=_cfg.http_timeout, user_agent=_cfg.http_user_agent)
    urls = descubrir_urls(_cfg, tienda, limite, http)
    if not urls:
        raise HTTPException(502, "el sitemap no devolvio ninguna URL")

    # 202: aceptado y encolado. El scrapeo tarda demasiado para hacerlo
    # dentro de la peticion.
    cid = id_barrido(tienda)
    _barridos.appendleft(
        {
            "correlationId": cid,
            "tienda": tienda,
            "estado": "encolado",
            "encolado": _ahora(),
            "urls": len(urls),
        }
    )
    tareas.add_task(_barrer, tienda, urls, cid)
    return {"estado": "encolado", "tienda": tienda, "urls": len(urls), "correlationId": cid}


@app.get("/scrape/{tienda}/status", summary="Resultado del ultimo barrido")
def estado_barrido(tienda: str) -> dict[str, Any]:
    if tienda not in _ultimo:
        raise HTTPException(404, f"no hay barridos registrados para {tienda!r}")
    return _ultimo[tienda]


@app.get("/barridos", summary="Los ultimos barridos, del mas nuevo al mas viejo")
def barridos(limite: int = Query(20, ge=1, le=50)) -> list[dict[str, Any]]:
    return list(_barridos)[:limite]


@app.get("/barridos/{correlation_id}", summary="Un barrido por su correlationId")
def barrido(correlation_id: str) -> dict[str, Any]:
    registro = _registro_barrido(correlation_id)
    if registro is None:
        raise HTTPException(404, f"no hay registro del barrido {correlation_id!r} en esta maquina")
    return registro


@app.get("/productos/{tienda}/{external_id}", summary="Un producto")
def producto(tienda: str, external_id: str) -> dict[str, Any]:
    p = _repo.obtener(tienda, external_id)
    if p is None or not es_vestimenta(p):
        raise HTTPException(404, "producto no encontrado")
    return p.model_dump(mode="json")


@app.get("/productos/{tienda}/{external_id}/historial", summary="Historial de precios")
def historial(
    tienda: str,
    external_id: str,
    limite: int = Query(100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    p = _repo.obtener(tienda, external_id)
    if p is None or not es_vestimenta(p):
        raise HTTPException(404, "producto no encontrado")
    return [o.model_dump(mode="json") for o in _repo.historial(tienda, external_id, limite)]
