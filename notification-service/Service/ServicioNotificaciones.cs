using Notification_Service.Observabilidad;
using System.Text.Json;
using Notification_Service.Correo;
using Notification_Service.Exceptions;
using Notification_Service.Models.Eventos;
using Notification_Service.Repository;
using Notification_Service.Seguidores;

namespace Notification_Service.Service;

// El trabajo de un mensaje: validar el sobre, buscar a quienes siguen la prenda,
// resolver sus correos, y mandar a cada uno sin repetir. Lanza
// ErrorDefinitivoException cuando el mensaje no sirve (va a la DLQ); cualquier
// otra excepcion es recuperable y hace que el mensaje no se borre.
public sealed class ServicioNotificaciones(
    ISeguidoresClient seguidores,
    IDirectorioCorreos directorio,
    INotificacionesRepository repositorio,
    IBandejaCorreos bandeja,
    IEnviadorCorreo enviador,
    IConfiguration config,
    ILogger<ServicioNotificaciones> log,
    RegistroTrazas? trazas = null)
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);
    private static readonly HashSet<string> TiposValidos = ["precio.bajo", "oferta.agotada", "oferta.repuesta", TipoBienvenida];

    // Llega por otro topico (cep-cuentas) a la misma cola: el gateway lo publica
    // cuando alguien entra con Google. Va a una sola persona, la del evento.
    public const string TipoBienvenida = "cuenta.creada";

    // Cuánto puede pasar entre que se crea la cuenta y el primer inicio de
    // sesión para contar como registro (Google crea la cuenta en ese mismo paso).
    public static readonly TimeSpan VentanaRegistro = TimeSpan.FromMinutes(15);
    private readonly string sitioUrl = (config["SITIO_URL"] ?? "https://www.cacha-el-precio.com").TrimEnd('/');

    public async Task ProcesarAsync(string cuerpo, int intento, CancellationToken ct)
    {
        SobreEvento sobre = Leer(cuerpo);

        using var _ = log.BeginScope("eventId={EventId} intento={Intento}", sobre.EventId, intento);
        using var __ = Correlacion.Iniciar(log, Correlacion.Validar(sobre.CorrelationId));

        IReadOnlyList<string> subs;
        CorreoSalida plantilla;
        if (sobre.Type == TipoBienvenida)
        {
            // Un solo destinatario: quien entro. El eventId sale de su sub, asi que
            // aunque entre mil veces el correo se manda una (YaEnviadoAsync, abajo).
            string sub = LeerSub(sobre);
            // Solo al registrarse: el gateway publica en cada inicio de sesión, y
            // a una cuenta que ya existía no se le da la bienvenida (01-12).
            DateTimeOffset? creada = await directorio.CreadaEnAsync(sub, ct);
            if (creada is not null && sobre.OccurredAt - creada.Value > VentanaRegistro)
            {
                log.LogInformation("La cuenta {Sub} se creó el {Creada:u}: no es un registro, no hay bienvenida", sub, creada);
                return;
            }
            subs = [sub];
            plantilla = PlantillaCorreo.Bienvenida(sitioUrl);
            if (trazas is not null) await trazas.AnotarAsync("bienvenida-recibida", ct);
        }
        else
        {
            DatosCambioOferta datos = LeerDatos(sobre);
            if (trazas is not null) await trazas.AnotarAsync("cambio-recibido", ct);

            subs = await seguidores.ObtenerSeguidoresAsync(datos.ProductId, ct);
            if (subs.Count == 0)
            {
                log.LogInformation("Nadie sigue el producto {ProductId}; no hay a quien avisar", datos.ProductId);
                return;
            }
            plantilla = PlantillaCorreo.Construir(sobre.Type, datos, sitioUrl);
        }

        foreach (var sub in subs)
        {
            if (await repositorio.YaEnviadoAsync(sobre.EventId, sub, ct))
            {
                log.LogInformation("Ya se le habia avisado a {Sub}; se salta", sub);
                if (trazas is not null) await trazas.AnotarAsync("aviso-repetido-saltado", ct);
                continue;
            }

            string? correo = await directorio.ObtenerCorreoAsync(sub, ct);
            if (correo is null) continue; // sin email verificado: ya se registro el motivo

            try
            {
                await enviador.EnviarAsync(plantilla with { Para = correo }, ct);
            }
            catch (ErrorDefinitivoException e)
            {
                // Direccion rechazada por el servidor: se salta a esta persona, no
                // se manda todo el evento a la DLQ (bloquearia a los demas).
                log.LogWarning("Se salta a {Sub}: {Razon}", sub, e.Razon);
                continue;
            }

            // Se marca DESPUES de enviar: si la marca fallara (base caida justo
            // aqui), el mensaje no se borra y el reintento reenviaria a esta
            // persona. Es at-least-once a proposito: para un aviso, un duplicado
            // raro molesta menos que un correo perdido. (Deuda consciente, README.)
            await repositorio.MarcarEnviadoAsync(sobre.EventId, sub, sobre.Type, ct);
            log.LogInformation("Aviso enviado a {Sub}", sub);
            if (trazas is not null) await trazas.AnotarAsync("aviso-enviado", ct);
            await GuardarEnBandejaAsync(sobre, plantilla with { Para = correo }, ct);
        }
    }

    // La copia para el panel es un extra: si falla, el aviso ya salio y quedo
    // marcado, asi que no se reintenta el mensaje por esto.
    private async Task GuardarEnBandejaAsync(SobreEvento sobre, CorreoSalida correo, CancellationToken ct)
    {
        try
        {
            await bandeja.GuardarAsync(sobre.EventId, sobre.Type, enviador.Modo, correo, ct);
        }
        catch (Exception e) when (e is not OperationCanceledException)
        {
            log.LogWarning(e, "No se pudo guardar la copia del correo en la bandeja");
        }
    }

    private static SobreEvento Leer(string cuerpo)
    {
        SobreEvento? sobre;
        try
        {
            sobre = JsonSerializer.Deserialize<SobreEvento>(cuerpo, Json);
        }
        catch (JsonException e)
        {
            throw new ErrorDefinitivoException("JSON del sobre invalido", e);
        }
        if (sobre is null)
            throw new ErrorDefinitivoException("el cuerpo del mensaje es nulo");
        if (!TiposValidos.Contains(sobre.Type))
            throw new ErrorDefinitivoException($"type desconocido: {sobre.Type}");
        if (sobre.Version != 1)
            throw new ErrorDefinitivoException($"version no soportada: {sobre.Version}");
        return sobre;
    }

    private static string LeerSub(SobreEvento sobre)
    {
        string? sub = sobre.Data.ValueKind == JsonValueKind.Object && sobre.Data.TryGetProperty("sub", out var v)
            ? v.GetString()
            : null;
        if (string.IsNullOrWhiteSpace(sub) || sub.Length > 128)
            throw new ErrorDefinitivoException("`data.sub` ausente o invalido en cuenta.creada");
        return sub;
    }

    private static DatosCambioOferta LeerDatos(SobreEvento sobre)
    {
        DatosCambioOferta? datos;
        try
        {
            datos = sobre.Data.Deserialize<DatosCambioOferta>(Json);
        }
        catch (JsonException e)
        {
            throw new ErrorDefinitivoException("`data` del sobre invalido", e);
        }
        if (datos is null || datos.ProductId <= 0)
            throw new ErrorDefinitivoException("`data.productId` ausente o invalido");
        return datos;
    }
}
