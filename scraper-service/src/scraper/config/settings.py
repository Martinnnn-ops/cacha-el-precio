# src/scraper/config/settings.py
"""
Configuracion del servicio, leida del entorno o del .env.

Se usa pydantic-settings en vez de os.getenv suelto por dos motivos:
valida los tipos al arrancar (un HTTP_TIMEOUT="abc" revienta al inicio
y no a mitad de un scrapeo), y deja la configuracion en un solo sitio
en lugar de repartida en llamadas a getenv por todo el codigo.

Las claves son las mismas que ya estan en .env.example.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # no reventar si el .env trae claves de mas
    )

    # --- aplicacion ---
    app_name: str = "cacha-el-precio-scrapper"
    app_env: str = "development"
    log_level: str = "INFO"

    # --- base de datos ---
    database_url: str | None = None

    # --- cliente HTTP ---
    http_timeout: float = 30.0
    http_max_retries: int = 3
    # Identificarse es lo correcto donde el sitio lo permite.
    # Ojo: converse.cl devuelve 403 a cualquier UA que no sea de
    # navegador, y su robots.txt bloquea a todos los bots menos Google,
    # Bing, WhatsApp y Facebook. Ver la nota en el README.
    http_user_agent: str = "CachaElPrecioBot/1.0 (+contacto@ejemplo.cl)"

    # --- imagenes ---
    image_max_width: int = 800
    image_max_height: int = 800
    image_card_size: int = Field(default=400, ge=1)
    image_max_download_bytes: int = Field(default=8 * 1024 * 1024, ge=1024)
    image_max_pixels: int = Field(default=40_000_000, ge=1)
    image_webp_quality: int = Field(default=82, ge=1, le=100)

    # --- Product Service ---
    # URL base del microservicio que atiende al frontend. Si esta
    # definida, cada barrido crea o actualiza los productos en su
    # catalogo (sync por API HTTP). Si no, el scraper solo guarda en su
    # propia base y el frontend no ve datos nuevos.
    product_service_url: str | None = None

    # --- Publicacion de ofertas (EP3, flujo 1) ---
    # http = POST /api/products directo a Product Service (lo de siempre).
    # cola = POST /ingesta del API Gateway, que deja la prenda en la cola
    #        cep-ofertas-crudas; si Product Service esta caido, no se pierde.
    # Con cola hacen falta la URL de la ingesta y el client del scraper en
    # Cognito (client_credentials, scope ingesta). Ver docs/MENSAJERIA.md.
    modo_publicacion: Literal["http", "cola"] = "http"
    api_gateway_url_ingesta: str | None = None
    cognito_token_url: str | None = None
    cognito_dominio: str | None = None
    cognito_region: str | None = None
    cognito_scraper_client_id: str | None = None
    cognito_scraper_client_secret: str | None = None
    cognito_scraper_scope: str | None = None

    def url_token_cognito(self) -> str | None:
        """La de COGNITO_TOKEN_URL, o la que se arma con el dominio de Cognito."""
        if self.cognito_token_url:
            return self.cognito_token_url
        if self.cognito_dominio:
            region = self.cognito_region or self.aws_region
            return f"https://{self.cognito_dominio}.auth.{region}.amazoncognito.com/oauth2/token"
        return None

    def faltantes_para_cola(self) -> list[str]:
        """Las variables que faltan para publicar en la cola (vacia = todo listo)."""
        requeridas = {
            "API_GATEWAY_URL_INGESTA": self.api_gateway_url_ingesta,
            "COGNITO_DOMINIO o COGNITO_TOKEN_URL": self.url_token_cognito(),
            "COGNITO_SCRAPER_CLIENT_ID": self.cognito_scraper_client_id,
            "COGNITO_SCRAPER_CLIENT_SECRET": self.cognito_scraper_client_secret,
            "COGNITO_SCRAPER_SCOPE": self.cognito_scraper_scope,
        }
        return [nombre for nombre, valor in requeridas.items() if not valor]

    # --- Stream de precios (EA3/EFT, Kinesis) ---
    # Con el nombre del stream definido, cada precio capturado se manda tambien a
    # Kinesis (cep-precios) para que product-service calcule el precio habitual.
    # Sin el, el barrido corre igual y no manda nada. Ver docs/PLAN-EFT.md §5.
    kinesis_precios_stream: str | None = None
    kinesis_region: str | None = None

    def region_kinesis(self) -> str:
        """La de KINESIS_REGION, o la de S3/AWS si no se fija aparte."""
        return self.kinesis_region or self.aws_region

    # --- almacenamiento S3 ---
    aws_region: str = "us-east-1"
    aws_s3_bucket: str | None = None
    aws_s3_public_base_url: str | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None

    # --- scraper ---
    scraper_request_delay: float = Field(default=1.0, ge=0)
    scraper_max_concurrent_requests: int = Field(default=5, ge=1)

    # --- tiendas ---
    converse_base_url: str = "https://www.converse.cl"
    falabella_base_url: str = "https://www.falabella.com"

    # Sitemap de fichas de producto de cada tienda. Es de donde salen
    # las URLs a barrer, en vez de adivinar patrones o pasear el
    # catalogo pagina a pagina.
    falabella_sitemap: str = (
        "https://www.falabella.com/static/site/sitemaps/pdp/pdp_cl_FA_COM-index.xml"
    )
    # Falabella protege las fichas individuales con un WAF, pero sus
    # listados publicos incluyen en __NEXT_DATA__ todos los datos que
    # necesitamos. Se recorren pocas paginas de categorias de vestimenta:
    # cada una contiene hasta 60 productos, con mucha menos carga para la
    # tienda que descargar una ficha por producto.
    falabella_listing_categories: str = (
        "https://www.falabella.com/falabella-cl/category/cat1320010/Poleras-Hombre,"
        "https://www.falabella.com/falabella-cl/category/cat850068/Zapatillas-Mujer,"
        # 30-11-2026: el foco del catalogo es calzado de marca y faltaba el de hombre.
        "https://www.falabella.com/falabella-cl/category/cat850064/Zapatillas-Hombre,"
        # 30-11-2026: para que el catalogo crezca. Cada pagina de listado trae
        # ~48 prendas en UN pedido, la fuente mas rendidora de todas.
        "https://www.falabella.com/falabella-cl/category/CATG35031/Poleras-Mujer,"
        "https://www.falabella.com/falabella-cl/category/cat7500027/Polerones-hombre,"
        "https://www.falabella.com/falabella-cl/category/cat7350055/Polerones-Mujer,"
        "https://www.falabella.com/falabella-cl/category/cat7450073/Jeans-Hombre,"
        "https://www.falabella.com/falabella-cl/category/CATG34996/Jeans-Mujer,"
        "https://www.falabella.com/falabella-cl/category/cat6930355/Zapatillas-deportivas-hombre,"
        "https://www.falabella.com/falabella-cl/category/cat7500146/Zapatillas-deportivas-mujer"
    )
    falabella_listing_pages: int = Field(default=3, ge=1, le=20)
    # Paris publica 43 sitemaps mezclando marcas, categorias y productos.
    # Se apunta directo a uno de productos (50.000 URLs) en vez de al
    # indice, para no bajar los de categorias que no sirven aqui.
    paris_sitemap: str = "https://www.paris.cl/sitemaps/sitemap_products_es_cl_0.xml"
    # 1P = productos propios de Ripley. Hay tambien _3P (marketplace).
    ripley_sitemap: str = "https://simple.ripley.cl/sitemap_ripley_productos_1P.xml"
    hites_sitemap: str = "https://www.hites.com/sitemap_0-product.xml"
    # H&M publica varios sitemaps de productos. Se usa uno directo para
    # mantener cada barrido acotado y no recorrer el índice completo.
    hym_sitemap: str = "https://cl.hm.com/sitemap/product-0.xml"
    # lapolar.cl publica en robots.txt este índice de abc.cl; el catálogo
    # comercial y sus fichas están actualmente bajo ese dominio.
    lapolar_sitemap: str = "https://www.abc.cl/sitemap_0-product.xml"
    # Sparta mezcla fichas y paginas normales en el mismo sitemap; las
    # que no son producto se reportan como "sin producto", no como fallo.
    # De los tres sub-sitemaps de Sparta, el -1-2 es 99% fichas; el
    # -1-1 es mitad categorias. Medido el 03/09/2026.
    sparta_sitemap: str = "https://sparta.cl/media/sparta/sitemap-1-2.xml"
    # Marathon (30-11-2026): multimarca deportiva con los mismos modelos que
    # Falabella, Paris y Hites. Su indice tiene un sitemap de productos y
    # otro de categorias; se apunta directo al de productos.
    marathon_sitemap: str = "https://www.marathon.cl/sitemap-Product-SiteMap-ImageMarathonChile.xml"
    # Skechers (30-11-2026): la tienda oficial, para comparar el precio de la
    # marca contra el de los retailers. El sitemap 0 de productos trae solo fichas.
    skechers_sitemap: str = "https://www.skechers.cl/sitemap_0-product.xml"

    # --- barrido enfocado (30-11-2026) ---
    # Modelos que se venden en varias tiendas. Cada barrido los busca PRIMERO
    # en todas, y recien despues sigue con el catalogo general. Sin esto cada
    # tienda entregaba una muestra al azar de miles de productos y las
    # muestras casi no coincidian: de 749 productos, 1 estaba en dos tiendas.
    # Se cambia sin redesplegar con MODELOS_ANCLA (separados por coma).
    modelos_ancla: str = (
        "adidas grand court,adidas vl court,adidas runfalcon,adidas duramo,"
        "adidas superstar,adidas samba,adidas campus,"
        "nike court vision,nike air max,nike air force 1,nike revolution,nike dunk low,"
        "puma carina,puma smash,puma rebound,puma suede,"
        "new balance 515,new balance 574,new balance 530,"
        # 30-11-2026: medidos en los sitemaps, cada uno esta en 2+ tiendas
        # contando el buscador de Falabella. "blazer" no: calza con la chaqueta.
        "adidas gazelle,nike pegasus,nike downshifter,nike jordan,puma caven,"
        "new balance 9060,converse chuck taylor,vans old skool,skechers go walk,"
        # 30-11-2026: modelos que ya estaban en el catalogo y aparecen en las 4
        # tiendas grandes (Falabella, Paris, Hites, Marathon). La Pacific entro
        # al catalogo por una categoria, de casualidad: sin ancla, la mayoria
        # de sus colores en Falabella quedaba fuera. "Tensaur" no: es de nino.
        "nike pacific,nike run defy,nike quest,nike precision,"
        "adidas supernova,adidas predator,adidas galaxy,adidas adizero,"
        "puma flexfocus,puma king,new balance 1000"
    )

    @property
    def anclas(self) -> list[tuple[str, str]]:
        """(marca, modelo) de cada ancla: "new balance 515" -> ("new balance", "515")."""
        marcas = (
            "new balance",
            "adidas",
            "nike",
            "puma",
            "asics",
            "reebok",
            "skechers",
            "converse",
            "vans",
        )
        pares: list[tuple[str, str]] = []
        for crudo in self.modelos_ancla.split(","):
            texto = " ".join(crudo.lower().split())
            if not texto:
                continue
            marca = next((m for m in marcas if texto.startswith(m + " ")), "")
            pares.append((marca, texto[len(marca) :].strip() if marca else texto))
        return pares

    @property
    def falabella_busquedas_ancla(self) -> list[str]:
        """Una busqueda de Falabella por modelo ancla (su robots.txt la permite)."""
        return [
            "https://www.falabella.com/falabella-cl/search?Ntt="
            + "+".join(f"{marca} {modelo}".split())
            for marca, modelo in self.anclas
        ]

    @property
    def falabella_listing_urls(self) -> list[str]:
        """Paginas de listado a barrer, sin duplicar la primera pagina."""
        bases = [url.strip() for url in self.falabella_listing_categories.split(",") if url.strip()]
        return [
            base if pagina == 1 else f"{base}?page={pagina}"
            for base in bases
            for pagina in range(1, self.falabella_listing_pages + 1)
        ]

    @property
    def es_produccion(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def s3_public_base_url(self) -> str | None:
        if self.aws_s3_public_base_url:
            return self.aws_s3_public_base_url.rstrip("/")
        if self.aws_s3_bucket:
            return f"https://{self.aws_s3_bucket}.s3.{self.aws_region}.amazonaws.com"
        return None


@lru_cache
def get_settings() -> Settings:
    """
    Instancia unica. El lru_cache evita releer el .env en cada llamada
    y garantiza que todo el proceso ve la misma configuracion.
    """
    return Settings()
