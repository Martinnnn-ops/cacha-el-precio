using Amazon.Kinesis;
using Amazon.Kinesis.Model;
using Microsoft.EntityFrameworkCore;
using Product_Service.Data;

namespace Product_Service.Streaming;

// Lo que ve el panel de admin del flujo 3 (Kinesis): el stream, el marcador del
// lector y lo que salió de ahí (lecturas, cambios de precio y precios fuera de
// lo habitual). Ruta /internal, solo alcanzable dentro de la red del compose;
// el gateway la publica con el grupo admin, igual que la auditoría.
public static class EndpointsKinesis
{
    // Ventana para buscar cambios de precio entre lecturas seguidas: cubre
    // varios barridos (uno cada 3 h) sin recorrer todo el historial.
    private const int HorasCambios = 72;

    public static void MapKinesis(this IEndpointRouteBuilder app)
    {
        app.MapGet("/internal/kinesis", async (int? limite, ProductDbContext db, IServiceProvider sp,
            IConfiguration config, CancellationToken ct) =>
        {
            int n = Math.Clamp(limite ?? 15, 1, 100);
            var ahora = DateTimeOffset.UtcNow;

            // El marcador (checkpoint): hasta qué registro de cada shard llegó el lector.
            var checkpoints = await db.CheckpointsStream.AsNoTracking()
                .OrderBy(c => c.StreamShard)
                .Select(c => new { shard = c.StreamShard, secuencia = c.NumeroSecuencia, actualizadoEn = c.ActualizadoEn })
                .ToListAsync(ct);

            var contadores = new
            {
                procesadosUltimaHora = await db.EventosPrecioProcesados.CountAsync(e => e.ProcesadoEn >= ahora.AddHours(-1), ct),
                procesados24h = await db.EventosPrecioProcesados.CountAsync(e => e.ProcesadoEn >= ahora.AddHours(-24), ct),
                ofertasConHistorial = await db.EstadisticasPrecio.CountAsync(ct),
                ofertasConRango = await db.EstadisticasPrecio.CountAsync(e => e.Muestras >= EstadisticasPrecioHabitual.MuestrasMinimas, ct),
                lecturasGuardadas = await db.ObservacionesPrecio.CountAsync(ct),
                muestrasMinimas = EstadisticasPrecioHabitual.MuestrasMinimas
            };

            // Nombre y slug de cada oferta, para que el panel muestre prendas y no ids.
            var ofertas = db.ProductOffers.AsNoTracking();

            var ultimasLecturas = await db.ObservacionesPrecio.AsNoTracking()
                .OrderByDescending(o => o.CapturadoEn)
                .Take(n)
                .GroupJoin(ofertas, o => new { o.Store, o.ExternalId }, of => new { of.Store, of.ExternalId },
                    (o, of) => new { o, of })
                .SelectMany(x => x.of.DefaultIfEmpty(), (x, of) => new
                {
                    store = x.o.Store,
                    externalId = x.o.ExternalId,
                    precio = x.o.Precio,
                    capturadoEn = x.o.CapturadoEn,
                    nombre = of != null ? of.Product.ProductName : null,
                    slug = of != null ? of.Product.Slug : null
                })
                .OrderByDescending(x => x.capturadoEn)
                .ToListAsync(ct);

            // Cambios de precio: cada lectura comparada con la anterior de la misma
            // oferta (LAG). Es lo que Kinesis permite ver y una cola no: el stream
            // guarda cada precio, no solo el último.
            var cambios = await db.Database.SqlQuery<CambioPrecio>($"""
                SELECT c."Store", c."ExternalId", c."Anterior", c."Precio", c."CapturadoEn",
                       p."ProductName" AS "Nombre", p."Slug"
                FROM (
                    SELECT o."Store", o."ExternalId", o."Precio", o."CapturadoEn",
                           LAG(o."Precio") OVER (PARTITION BY o."Store", o."ExternalId" ORDER BY o."CapturadoEn") AS "Anterior"
                    FROM product."ObservacionesPrecio" o
                    WHERE o."CapturadoEn" >= {ahora.AddHours(-HorasCambios)}
                ) c
                LEFT JOIN product."ProductOffers" po ON po."Store" = c."Store" AND po."ExternalId" = c."ExternalId"
                LEFT JOIN product."Products" p ON p."ProductId" = po."ProductId"
                WHERE c."Anterior" IS NOT NULL AND c."Anterior" <> c."Precio"
                ORDER BY c."CapturadoEn" DESC
                LIMIT {n}
                """).ToListAsync(ct);

            // Fuera de lo habitual: el último precio comparado con su rango
            // (promedio ± una desviación). Se calcula aquí con la misma función
            // que usa la ficha, para que el panel y la ficha digan lo mismo.
            var conRango = await db.EstadisticasPrecio.AsNoTracking()
                .Where(e => e.Muestras >= EstadisticasPrecioHabitual.MuestrasMinimas)
                .ToListAsync(ct);
            var fuera = conRango
                .Select(e => new { e, rango = EstadisticasPrecioHabitual.Rango(e), ubicacion = EstadisticasPrecioHabitual.Clasificar(e, e.UltimoPrecio) })
                .Where(x => x.ubicacion is UbicacionPrecio.Bajo or UbicacionPrecio.Sobre)
                .Select(x => new
                {
                    x.e.Store,
                    x.e.ExternalId,
                    precio = x.e.UltimoPrecio,
                    piso = x.rango.Piso,
                    techo = x.rango.Techo,
                    muestras = x.e.Muestras,
                    ubicacion = x.ubicacion == UbicacionPrecio.Bajo ? "bajo" : "sobre",
                    // Cuánto se sale del rango, en % del borde que cruzó.
                    desvioPct = x.ubicacion == UbicacionPrecio.Bajo
                        ? Math.Round(100.0 * (x.rango.Piso - x.e.UltimoPrecio) / x.rango.Piso, 1)
                        : Math.Round(100.0 * (x.e.UltimoPrecio - x.rango.Techo) / x.rango.Techo, 1),
                    capturadoEn = x.e.UltimaCaptura
                })
                .OrderByDescending(x => x.desvioPct)
                .Take(n)
                .ToList();

            var claves = fuera.Select(f => f.Store + "|" + f.ExternalId).ToList();
            var nombres = await ofertas
                .Where(of => claves.Contains(of.Store + "|" + of.ExternalId))
                .Select(of => new { clave = of.Store + "|" + of.ExternalId, of.Product.ProductName, of.Product.Slug })
                .ToListAsync(ct);
            var fueraDeRango = fuera.Select(f =>
            {
                var nom = nombres.FirstOrDefault(x => x.clave == f.Store + "|" + f.ExternalId);
                return new
                {
                    store = f.Store,
                    externalId = f.ExternalId,
                    f.precio,
                    f.piso,
                    f.techo,
                    f.muestras,
                    f.ubicacion,
                    f.desvioPct,
                    f.capturadoEn,
                    nombre = nom?.ProductName,
                    slug = nom?.Slug
                };
            }).ToList();

            return Results.Ok(new
            {
                stream = await DescribirStreamAsync(sp, config, ct),
                checkpoints,
                contadores,
                ultimasLecturas,
                cambios,
                horasCambios = HorasCambios,
                fueraDeRango
            });
        });
    }

    // Estado del stream según AWS. Sin Kinesis configurado (local, pruebas) o si
    // AWS no responde, el panel igual muestra lo que hay en la base.
    private static async Task<object> DescribirStreamAsync(IServiceProvider sp, IConfiguration config, CancellationToken ct)
    {
        string nombre = config["KINESIS_PRECIOS_STREAM"] ?? "";
        var kinesis = sp.GetService<IAmazonKinesis>();
        if (string.IsNullOrWhiteSpace(nombre) || kinesis is null)
            return new { nombre, configurado = false };

        try
        {
            var r = await kinesis.DescribeStreamSummaryAsync(new DescribeStreamSummaryRequest { StreamName = nombre }, ct);
            var s = r.StreamDescriptionSummary;
            return new
            {
                nombre,
                configurado = true,
                estado = s.StreamStatus?.Value,
                shards = s.OpenShardCount,
                retencionHoras = s.RetentionPeriodHours,
                modo = s.StreamModeDetails?.StreamMode?.Value,
                creadoEn = s.StreamCreationTimestamp
            };
        }
        catch (Exception e) when (e is AmazonKinesisException or HttpRequestException)
        {
            return new { nombre, configurado = true, error = e.Message };
        }
    }
}

public sealed record CambioPrecio(string Store, string ExternalId, int Anterior, int Precio,
    DateTimeOffset CapturadoEn, string? Nombre, string? Slug);
