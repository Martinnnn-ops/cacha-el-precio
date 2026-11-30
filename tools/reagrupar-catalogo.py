#!/usr/bin/env python3
"""Reagrupa los productos que, con la clave canónica de hoy, son el mismo modelo.

POR QUÉ. Una oferta que ya existe se queda en su producto: product-service la busca
primero por (tienda, SKU), a propósito, para que el SKU sea estable aunque cambie
la normalización. La contracara es que afinar la clave (scraper-service,
domain/product_identity.py) solo agrupa bien las ofertas NUEVAS. Este script hace
la parte de las viejas, una vez, cuando la clave cambia.

QUÉ HACE, por cada grupo de productos con la misma clave nueva:
  - elige un sobreviviente: el que alguien guardó (deseado u outfit); si no, el más
    antiguo (menor ProductId). Si MÁS DE UNO aparece en un outfit, el grupo se salta:
    los outfits guardan ids dentro de un JSON y no se reescriben a ciegas;
  - mueve las ofertas al sobreviviente y suma las visitas;
  - pasa los deseados al sobreviviente (si la persona ya lo tenía, borra el repetido);
  - borra los demás productos (sus ofertas ya se movieron).
Y a TODOS los productos les deja la clave nueva, para que las ofertas nuevas los
encuentren.

No toca el historial de precios: las observaciones y estadísticas de Kinesis se
guardan por (tienda, SKU), no por producto. Lo que se pierde es la dirección
(/producto/<slug>) de los productos absorbidos.

USO, dentro del contenedor del scraper (trae psycopg y la clave canónica):
  docker compose exec -T scraper-api python - < tools/reagrupar-catalogo.py
  docker compose exec -T scraper-api python - --apply --respaldo /ruta < tools/reagrupar-catalogo.py
--apply exige --respaldo con la ruta de un respaldo que exista (tools/respaldar.sh).
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import sys
from pathlib import Path

import psycopg

try:  # en el contenedor el paquete está instalado; en el laptop, desde el repo
    from scraper.domain.product_identity import canonical_key
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scraper-service/src"))
    from scraper.domain.product_identity import canonical_key


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--respaldo", help="respaldo previo que debe existir (tools/respaldar.sh)")
    args = parser.parse_args()
    if args.apply and not (args.respaldo and os.path.exists(args.respaldo)):
        parser.error("--apply exige --respaldo con la ruta de un respaldo que exista")
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("falta DATABASE_URL (en el contenedor del scraper ya está)")

    with psycopg.connect(url, connect_timeout=10) as conn, conn.cursor() as cur:
        if args.apply:
            # Que nadie inserte ni mueva ofertas mientras se reagrupa.
            cur.execute(
                'LOCK TABLE product."Products", product."ProductOffers", '
                'product."PersonalItems" IN SHARE ROW EXCLUSIVE MODE'
            )
        cur.execute('SELECT "ProductId", "CanonicalKey", "ProductBrand", "ProductName" FROM product."Products"')
        productos = cur.fetchall()
        cur.execute('SELECT "ProductId", string_agg(DISTINCT "Store", \',\') FROM product."ProductOffers" GROUP BY 1')
        tiendas = dict(cur.fetchall())
        cur.execute('SELECT "Key" FROM product."PersonalItems" WHERE "Kind" = \'deseado\'')
        deseados = {int(k) for (k,) in cur.fetchall() if k.isdigit()}
        # Los outfits guardan {"Seleccion": {"torso": 123, ...}} (PersonalController).
        cur.execute('SELECT "Payload" FROM product."PersonalItems" WHERE "Kind" = \'outfit\'')
        en_outfit: set[int] = set()
        for (payload,) in cur.fetchall():
            try:
                seleccion = json.loads(payload).get("Seleccion") or {}
            except (json.JSONDecodeError, AttributeError):
                continue
            en_outfit.update(v for v in seleccion.values() if isinstance(v, int))

        def aparece_en_outfit(pid: int) -> bool:
            return pid in en_outfit

        nueva: dict[int, str] = {}
        grupos: dict[str, list[int]] = collections.defaultdict(list)
        for pid, clave, marca, nombre in productos:
            if clave.startswith("generica:"):
                continue  # las genéricas se identifican por SKU, no por nombre
            k = canonical_key(marca or "", nombre)
            nueva[pid] = k
            grupos[k].append(pid)

        fusiones, saltados = [], []
        for k, ids in grupos.items():
            if len(ids) < 2:
                continue
            con_outfit = [i for i in ids if aparece_en_outfit(i)]
            if len(con_outfit) > 1:
                saltados.append((k, ids))
                continue
            guardados = con_outfit or [i for i in ids if i in deseados]
            sobrevive = min(guardados) if guardados else min(ids)
            fusiones.append((k, sobrevive, [i for i in ids if i != sobrevive]))

        antes = sum(1 for v in tiendas.values() if v and "," in v)
        despues_tiendas: dict[str, set[str]] = collections.defaultdict(set)
        for pid in nueva:
            despues_tiendas[nueva[pid]].update((tiendas.get(pid) or "").split(","))
        despues = sum(1 for v in despues_tiendas.values() if len(v - {""}) > 1)
        cambian = sum(1 for pid, clave, *_ in productos if pid in nueva and nueva[pid] != clave)

        print(f"productos: {len(productos)} · grupos a fusionar: {len(fusiones)} "
              f"({sum(len(a) for _, _, a in fusiones)} productos absorbidos) · "
              f"saltados por outfits: {len(saltados)} · claves que cambian: {cambian}")
        print(f"productos en 2+ tiendas: antes {antes} · después {despues}")
        for k, s, a in fusiones[:15]:
            print(f"  {k}: queda {s}, absorbe {a}")
        if not args.apply:
            print("Solo auditoría. No se modificó la base.")
            return

        for _, sobrevive, absorbidos in fusiones:
            cur.execute('UPDATE product."ProductOffers" SET "ProductId" = %s WHERE "ProductId" = ANY(%s)',
                        (sobrevive, absorbidos))
            cur.execute('UPDATE product."Products" SET "Visits" = "Visits" + '
                        '(SELECT COALESCE(SUM("Visits"), 0) FROM product."Products" WHERE "ProductId" = ANY(%s)) '
                        'WHERE "ProductId" = %s', (absorbidos, sobrevive))
            for viejo in absorbidos:
                # Si la persona ya tenía el sobreviviente, el deseado repetido sobra.
                cur.execute('DELETE FROM product."PersonalItems" v WHERE v."Kind" = \'deseado\' AND v."Key" = %s '
                            'AND EXISTS (SELECT 1 FROM product."PersonalItems" s WHERE s."Owner" = v."Owner" '
                            'AND s."Kind" = \'deseado\' AND s."Key" = %s)', (str(viejo), str(sobrevive)))
                cur.execute('UPDATE product."PersonalItems" SET "Key" = %s WHERE "Kind" = \'deseado\' AND "Key" = %s',
                            (str(sobrevive), str(viejo)))
            cur.execute('DELETE FROM product."Products" WHERE "ProductId" = ANY(%s)', (absorbidos,))
        # Al final, con los absorbidos ya borrados, ninguna clave nueva choca con
        # el índice único: los que compartían clave eran del mismo grupo.
        borrados = {i for _, _, a in fusiones for i in a}
        saltados_ids = {i for _, ids in saltados for i in ids}
        for pid, clave, *_ in productos:
            if pid in nueva and pid not in borrados and pid not in saltados_ids and nueva[pid] != clave:
                cur.execute('UPDATE product."Products" SET "CanonicalKey" = %s WHERE "ProductId" = %s',
                            (nueva[pid], pid))
        conn.commit()
        print(f"Aplicado. Respaldo previo: {args.respaldo}")


if __name__ == "__main__":
    main()
