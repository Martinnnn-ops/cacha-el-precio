namespace Notification_Service.Seguidores;

// Traduce un `sub` de Cognito al correo verificado de esa persona. Devuelve null
// si no existe o el correo no esta verificado: a esa persona se la salta.
public interface IDirectorioCorreos
{
    Task<string?> ObtenerCorreoAsync(string sub, CancellationToken ct);

    // Cuándo se creó la cuenta, para que la bienvenida salga solo al registrarse
    // y no a quien ya tenía cuenta. null = no se sabe (local, pruebas): se manda.
    Task<DateTimeOffset?> CreadaEnAsync(string sub, CancellationToken ct) =>
        Task.FromResult<DateTimeOffset?>(null);
}
