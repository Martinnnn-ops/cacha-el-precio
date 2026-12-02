using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace CachaElPrecio.Gateway.Mensajeria;

// El correo de bienvenida. El front llama POST /cuenta/bienvenida justo después
// de entrar con Google, y el gateway publica cuenta.creada en el tópico
// cep-cuentas. Desde ahí lo reparte SNS: la regla del tópico lo deja pasar a
// cep-notificaciones y notification-service manda el correo.
//
// Se manda UNA vez por persona aunque entre muchas veces: el eventId no es al
// azar, sale del sub (siempre el mismo para la misma cuenta), y notification-
// service ya descarta un eventId que le mandó a esa persona (idempotencia).
// Por eso el gateway no necesita guardar quién ya recibió la bienvenida.
public sealed class Bienvenida(IAdministradorMensajeria mensajeria, TopologiaDeclarada topologia, ILogger<Bienvenida> log)
{
    public const string Topico = "cuentas";
    public const string Tipo = "cuenta.creada";
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    // El mismo sub siempre da el mismo Guid (los primeros 16 bytes de su SHA-256).
    public static Guid EventIdDe(string sub) =>
        new(SHA256.HashData(Encoding.UTF8.GetBytes("bienvenida:" + sub)).AsSpan(0, 16));

    public async Task<IResult> PublicarAsync(string sub, CancellationToken ct)
    {
        var eventId = EventIdDe(sub);
        var sobre = new JsonObject
        {
            ["eventId"] = eventId.ToString(),
            ["type"] = Tipo,
            ["version"] = 1,
            ["source"] = "gateway",
            ["occurredAt"] = DateTimeOffset.UtcNow,
            ["data"] = new JsonObject { ["sub"] = sub }
        };

        try
        {
            string messageId = await mensajeria.PublicarAsync(
                topologia.Completo(Topico), sobre.ToJsonString(Json), [new("type", "String", Tipo)], ct);
            log.LogInformation("Bienvenida publicada eventId={EventId} messageId={MessageId}", eventId, messageId);
            return Results.Accepted(value: new { eventId });
        }
        catch (Exception e) when (e is not OperationCanceledException)
        {
            // Que falle la bienvenida no debe estorbar el inicio de sesión: el
            // front la llama sin esperar respuesta.
            log.LogWarning(e, "No se pudo publicar la bienvenida eventId={EventId}", eventId);
            return Results.StatusCode(StatusCodes.Status503ServiceUnavailable);
        }
    }

    public static void Mapear(WebApplication app)
    {
        app.MapPost("/cuenta/bienvenida", (ClaimsPrincipal user, Bienvenida b, CancellationToken ct) =>
                b.PublicarAsync(user.FindFirstValue("sub")!, ct))
            .RequireAuthorization(p => p.RequireAuthenticatedUser().RequireClaim("sub"));
    }
}
