# src/scraper/main.py
"""
Punto de entrada del job de scraping.

Uso:
    scrapper tiendas
    scrapper barrer converse --urls urls.txt
    scrapper barrer converse --url https://www.converse.cl/algun-producto
    scrapper esquema          (crea las tablas en PostgreSQL)

Pensado para colgarlo de un timer de systemd o de cron. Devuelve 0 si
el barrido termino y 1 si fallaron TODAS las URLs, para que el timer
pueda marcar el fallo.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from pathlib import Path

from scraper.config.settings import Settings, get_settings
from scraper.domain.clothing import texto_parece_vestimenta
from scraper.infrastructure.database.repositories.product_repository import (
    RepositorioEnMemoria,
)
from scraper.infrastructure.http.client import HttpClient
from scraper.infrastructure.http.sitemap import leer_sitemap
from scraper.observabilidad import con_correlacion, configurar_logs, id_barrido
from scraper.scrapers.base.scraper_http import ScraperHttp
from scraper.scrapers.converse.scraper import ConverseScraper
from scraper.scrapers.falabella.scraper import FalabellaScraper
from scraper.scrapers.hites.scraper import HitesScraper
from scraper.scrapers.hym.scraper import HymScraper
from scraper.scrapers.lapolar.scraper import LaPolarScraper
from scraper.scrapers.marathon.scraper import MarathonScraper
from scraper.scrapers.paris.scraper import ParisScraper
from scraper.scrapers.ripley.scraper import RipleyScraper
from scraper.scrapers.skechers.scraper import SkechersScraper
from scraper.scrapers.sparta.scraper import SpartaScraper
from scraper.services.scraper_service import Scraper, ScraperService

log = logging.getLogger("scrapper")


def construir_repositorio(cfg: Settings):
    """
    PostgreSQL si hay DATABASE_URL; si no, memoria y un aviso claro.

    El aviso importa: sin el, un barrido nocturno mal configurado
    correria durante horas y tiraria todo lo scrapeado al salir.
    """
    if not cfg.database_url:
        log.warning(
            "DATABASE_URL no esta definida: se usara un repositorio EN MEMORIA "
            "y los datos se perderan al terminar."
        )
        return RepositorioEnMemoria()

    try:
        import psycopg
    except ModuleNotFoundError:
        log.error('psycopg no esta instalado. Instala el extra:  pip install -e ".[db]"')
        raise SystemExit(2) from None

    from scraper.infrastructure.database.repositories.postgres_product_repository import (
        RepositorioPostgres,
    )

    try:
        conexion = psycopg.connect(cfg.database_url, connect_timeout=10)
    except psycopg.OperationalError as e:
        # Un job por cron deja esto en su log. Una traza de Python de 15
        # lineas no dice que hacer; este mensaje si.
        log.error("no se pudo conectar a PostgreSQL: %s", str(e).splitlines()[0])
        log.error("  Si usas el compose:  docker compose up -d db")
        raise SystemExit(3) from None
    return RepositorioPostgres(conexion)


def construir_servicio(cfg: Settings, repo) -> ScraperService:
    http = HttpClient(timeout=cfg.http_timeout, user_agent=cfg.http_user_agent)
    # Argumentos explicitos y no **dict: un dict[str, float] desdibuja
    # los tipos y mypy no puede comprobar la llamada.
    demora = cfg.scraper_request_delay
    reintentos = cfg.http_max_retries
    scrapers: dict[str, Scraper] = {
        "converse": ConverseScraper(http, delay=demora, reintentos=reintentos),
        "falabella": FalabellaScraper(http, delay=demora, reintentos=reintentos),
        "paris": ParisScraper(http, delay=demora, reintentos=reintentos),
        "ripley": RipleyScraper(http, delay=demora, reintentos=reintentos),
        "hites": HitesScraper(http, delay=demora, reintentos=reintentos),
        "hym": HymScraper(http, delay=demora, reintentos=reintentos),
        "lapolar": LaPolarScraper(http, delay=demora, reintentos=reintentos),
        "marathon": MarathonScraper(http, delay=demora, reintentos=reintentos),
        "skechers": SkechersScraper(http, delay=demora, reintentos=reintentos),
        "sparta": SpartaScraper(http, delay=demora, reintentos=reintentos),
    }
    image_service = None
    if cfg.aws_s3_bucket:
        try:
            from scraper.image.downloader import ImageDownloader
            from scraper.image.processor import ImageProcessor
            from scraper.image.service import ProductImageService
            from scraper.infrastructure.storage.storage import S3ImageStorage
        except ModuleNotFoundError:
            log.error('faltan dependencias de imagen/S3. Instala: pip install -e ".[s3,imagen]"')
            raise SystemExit(2) from None

        public_base_url = cfg.s3_public_base_url
        assert public_base_url is not None
        image_service = ProductImageService(
            ImageDownloader(
                timeout=cfg.http_timeout,
                user_agent=cfg.http_user_agent,
                max_bytes=cfg.image_max_download_bytes,
            ),
            ImageProcessor(
                card_size=cfg.image_card_size,
                detail_width=cfg.image_max_width,
                detail_height=cfg.image_max_height,
                quality=cfg.image_webp_quality,
                max_pixels=cfg.image_max_pixels,
            ),
            S3ImageStorage(
                cfg.aws_s3_bucket,
                public_base_url,
                region=cfg.aws_region,
            ),
        )

    return ScraperService(
        scrapers, repo, delay=demora, image_service=image_service, sync_service=construir_sync(cfg)
    )


def construir_stream_precios(cfg: Settings):
    """
    Productor del stream de precios (Kinesis), o None si no esta configurado.
    Mismo patron que el S3 de imagenes: solo se arma si hace falta, y necesita
    boto3 (el extra `streaming`, que trae el mismo boto3 que `s3`).
    """
    if not cfg.kinesis_precios_stream:
        return None
    try:
        import boto3  # noqa: F401  (solo para avisar si falta antes de barrer)
    except ModuleNotFoundError:
        log.error(
            "KINESIS_PRECIOS_STREAM esta definido pero falta boto3. Instala el extra: "
            'pip install -e ".[streaming]"'
        )
        raise SystemExit(2) from None

    from scraper.infrastructure.streaming.kinesis_precios import PrecioStreamKinesis

    log.info("Stream de precios: %s", cfg.kinesis_precios_stream)
    return PrecioStreamKinesis(cfg.kinesis_precios_stream, region=cfg.region_kinesis())


def construir_sync(cfg: Settings):
    """
    Donde se publican las prendas. El barrido no lo sabe: ProductServiceSync
    recibe un cliente con sincronizar_producto() y no le importa cual es.
      · MODO_PUBLICACION=cola -> POST /ingesta -> SQS (EP3, flujo 1)
      · MODO_PUBLICACION=http -> POST /api/products (lo de siempre)

    Si hay stream de precios configurado, se le pasa para que ademas mande cada
    precio a Kinesis (EA3/EFT), sin que el modo de publicacion cambie.
    """
    from scraper.services.product_service_sync import ProductServiceSync

    stream = construir_stream_precios(cfg)

    if cfg.modo_publicacion == "cola":
        faltan = cfg.faltantes_para_cola()
        if faltan:
            # Mejor reventar al arrancar que barrer 20 tiendas y perderlo todo.
            raise SystemExit(
                "MODO_PUBLICACION=cola, pero faltan: "
                + ", ".join(faltan)
                + ". Salen de api-gateway.env y cognito.env (ver docs/MENSAJERIA.md)."
            )
        import httpx

        from scraper.infrastructure.http.ingesta_cola_client import IngestaColaClient, TokenCognito

        # faltantes_para_cola() ya comprobo que ninguno viene vacio.
        url_ingesta = cfg.api_gateway_url_ingesta or ""
        http = httpx.Client(timeout=cfg.http_timeout)
        token = TokenCognito(
            cfg.url_token_cognito() or "",
            cfg.cognito_scraper_client_id or "",
            cfg.cognito_scraper_client_secret or "",
            cfg.cognito_scraper_scope or "",
            http,
        )
        log.info("Publicacion por la cola: %s", url_ingesta)
        return ProductServiceSync(
            IngestaColaClient(url_ingesta, token, http, reintentos=cfg.http_max_retries),
            stream=stream,
        )

    if cfg.product_service_url:
        from scraper.infrastructure.http.product_service_client import ProductServiceClient

        return ProductServiceSync(
            ProductServiceClient(cfg.product_service_url, timeout=cfg.http_timeout),
            stream=stream,
        )
    return None


# De donde saca cada tienda sus URLs de producto.
def sitemap_de(cfg: Settings, tienda: str) -> str | None:
    return {
        "falabella": cfg.falabella_sitemap,
        "paris": cfg.paris_sitemap,
        "ripley": cfg.ripley_sitemap,
        "hites": cfg.hites_sitemap,
        "hym": cfg.hym_sitemap,
        "lapolar": cfg.lapolar_sitemap,
        "marathon": cfg.marathon_sitemap,
        "skechers": cfg.skechers_sitemap,
        "sparta": cfg.sparta_sitemap,
    }.get(tienda)


def descubrir_urls(cfg: Settings, tienda: str, limite: int, http: HttpClient) -> list[str]:
    """Obtiene las paginas que debe procesar una tienda."""
    if tienda == "falabella":
        # Primero las busquedas de los modelos ancla, despues las categorias.
        return (cfg.falabella_busquedas_ancla + cfg.falabella_listing_urls)[:limite]

    url = sitemap_de(cfg, tienda)
    if not url:
        return []
    # Paris/Hites/La Polar/Ripley/Marathon mezclan rubros dentro del sitemap. Leer sólo
    # ``limite * 4`` antes de clasificar hacía que los primeros muebles o
    # electrodomésticos agotaran el cupo y el barrido devolviera cero prendas.
    # Todas las tiendas leen una ventana grande del sitemap (30-11-2026): las
    # fichas de los modelos ancla tienen que poder ir primero aunque esten al
    # final. Es leer un XML mas largo, no pedir mas fichas a la tienda.
    ventana = max(limite * 200, 1000)
    crudas = leer_sitemap(url, http, max_urls=ventana)
    fichas = _solo_fichas(tienda, crudas)
    if tienda in _FILTRAR_SLUG_VESTIMENTA:
        fichas = [url_ficha for url_ficha in fichas if texto_parece_vestimenta(url_ficha)]
    return primero_las_anclas(fichas, cfg.anclas)[:limite]


def primero_las_anclas(urls: list[str], anclas: list[tuple[str, str]]) -> list[str]:
    """
    Reordena las fichas: primero las de un modelo ancla, despues el resto.

    No descarta nada, solo cambia el orden, asi el cupo del barrido se gasta
    primero en lo que se puede comparar entre tiendas. El orden de cada grupo
    se mantiene: el mismo sitemap da las mismas fichas en cada barrido, que es
    lo que le da puntos seguidos al historial.
    """
    patrones = [_patron_ancla(modelo) for _, modelo in anclas]
    ancla = [u for u in urls if any(p.search(u.lower()) for p in patrones)]
    vistas = set(ancla)
    return ancla + [u for u in urls if u not in vistas]


def _patron_ancla(modelo: str) -> re.Pattern[str]:
    # "air force 1" -> calza con "air-force-1" en la URL, como palabra entera:
    # "515" no debe calzar dentro de un SKU como "2000515990".
    tramo = "-".join(re.escape(t) for t in modelo.split())
    return re.compile(rf"(?:^|[/_-]){tramo}(?:$|[/_.-])")


# Registro unico de tiendas: lo usan tanto el filtro de URLs como el
# comando "tiendas", que no debe necesitar la base para responder.
_TIENDAS: dict[str, type[ScraperHttp]] = {
    "converse": ConverseScraper,
    "falabella": FalabellaScraper,
    "paris": ParisScraper,
    "ripley": RipleyScraper,
    "hites": HitesScraper,
    "hym": HymScraper,
    "lapolar": LaPolarScraper,
    "marathon": MarathonScraper,
    "skechers": SkechersScraper,
    "sparta": SpartaScraper,
}

# Ripley se suma el 30-11-2026: su sitemap de productos trae consolas, hornos y
# maquillaje mezclados con la ropa (~21% de las URLs son vestimenta). Sin el
# filtro, un barrido de 250 gastaria ~200 pedidos en fichas que se descartan.
# Marathon vende ademas raquetas, balones y suplementos (30-11-2026).
_FILTRAR_SLUG_VESTIMENTA = {"paris", "hites", "lapolar", "ripley", "marathon"}


def _solo_fichas(tienda: str, urls: list[str]) -> list[str]:
    """Aplica el filtro de URLs del scraper de esa tienda, si tiene."""
    clase = _TIENDAS.get(tienda)
    return clase.urls_de_producto(urls) if clase else urls


def leer_urls(args: argparse.Namespace, cfg: Settings) -> list[str]:
    if getattr(args, "sitemap", False):
        if not sitemap_de(cfg, args.tienda):
            log.error("la tienda %s no tiene una fuente automatica configurada", args.tienda)
            raise SystemExit(2)
        http = HttpClient(timeout=cfg.http_timeout, user_agent=cfg.http_user_agent)
        return descubrir_urls(cfg, args.tienda, args.limite, http)
    if args.url:
        return list(args.url)
    ruta = Path(args.urls)
    if not ruta.is_file():
        log.error("no existe el archivo de URLs: %s", ruta)
        raise SystemExit(2)
    # Se ignoran lineas vacias y comentarios para poder anotar el fichero.
    return [
        linea.strip()
        for linea in ruta.read_text(encoding="utf-8").splitlines()
        if linea.strip() and not linea.lstrip().startswith("#")
    ]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="scrapper", description="Scraper de Cacha el Precio")
    sub = p.add_subparsers(dest="comando", required=True)

    sub.add_parser("tiendas", help="lista las tiendas con scraper disponible")
    sub.add_parser("esquema", help="crea las tablas en PostgreSQL")

    b = sub.add_parser("barrer", help="scrapea una tienda")
    b.add_argument("tienda")
    origen = b.add_mutually_exclusive_group(required=True)
    origen.add_argument("--urls", help="archivo con una URL por linea")
    origen.add_argument("--url", action="append", help="URL suelta (repetible)")
    origen.add_argument(
        "--sitemap", action="store_true", help="descubre las URLs desde el sitemap de la tienda"
    )
    b.add_argument(
        "--limite",
        type=int,
        default=50,
        help="maximo de URLs a barrer con --sitemap (por defecto 50)",
    )

    d = sub.add_parser("descubrir", help="lista URLs de producto desde el sitemap")
    d.add_argument("tienda")
    d.add_argument("--limite", type=int, default=20)

    args = p.parse_args(argv)
    cfg = get_settings()
    configurar_logs(cfg.log_level)

    # "tiendas" y "descubrir" no tocan la base: se resuelven antes de
    # abrir conexion, para que sigan funcionando con la base apagada.
    if args.comando == "tiendas":
        for t in _TIENDAS:
            sm = sitemap_de(cfg, t)
            print(
                f"{t}\t{'fuente automatica disponible' if sm else 'hay que dar URLs autorizadas'}"
            )
        return 0

    if args.comando == "descubrir":
        if not sitemap_de(cfg, args.tienda):
            log.error("la tienda %s no tiene una fuente automatica configurada", args.tienda)
            return 2
        http = HttpClient(timeout=cfg.http_timeout, user_agent=cfg.http_user_agent)
        for u in descubrir_urls(cfg, args.tienda, args.limite, http):
            print(u)
        return 0

    repo = construir_repositorio(cfg)

    if args.comando == "esquema":
        if not hasattr(repo, "crear_esquema"):
            log.error("el esquema solo se puede crear contra PostgreSQL")
            return 2
        repo.crear_esquema()
        log.info("esquema creado")
        return 0

    servicio = construir_servicio(cfg, repo)

    with con_correlacion(id_barrido(args.tienda)):
        resultado = servicio.ejecutar(args.tienda, leer_urls(args, cfg))
    print(resultado.resumen())
    # Que fallen todas suele significar que la tienda cambio o que no
    # hay red; eso si merece marcar el job como fallido.
    fallo_total = resultado.urls_pedidas and resultado.urls_ok == 0
    return 1 if fallo_total or resultado.errores_guardado else 0


if __name__ == "__main__":
    sys.exit(main())
