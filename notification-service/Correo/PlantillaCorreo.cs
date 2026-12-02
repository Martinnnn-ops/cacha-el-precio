using System.Globalization;
using System.Net;
using Notification_Service.Models.Eventos;

namespace Notification_Service.Correo;

// Arma el asunto y los dos cuerpos (HTML y texto) de cada tipo de aviso.
//
// El HTML va con tablas y estilos en linea a proposito: Gmail y Outlook ignoran
// las hojas de estilo y el flex/grid, y una tabla de 560 px es lo que se ve
// igual en todos. La estetica es la del sitio (editorial/papel): fondo papel,
// serif de display (Georgia, porque Fraunces no carga en los clientes de correo)
// y acento carbon. Colores en frontend/src/assets/base.css.
public static class PlantillaCorreo
{
    private static readonly CultureInfo Clp = CultureInfo.GetCultureInfo("es-CL");

    private const string Fondo = "#efeae0";
    private const string Tinta = "#22271f";
    private const string Suave = "#615e51";
    private const string SuaveClaro = "#8a8373";
    private const string Linea = "#e2dccc";
    private const string Carbon = "#2c2922";
    private const string Sans = "Helvetica,Arial,sans-serif";
    private const string Serif = "Georgia,'Times New Roman',serif";

    public static readonly string[] Tipos = ["precio.bajo", "oferta.agotada", "oferta.repuesta", "cuenta.creada"];

    // Lo que cambia entre un tipo de aviso y otro.
    private sealed record Aviso(
        string Asunto, string Etiqueta, string Color, string Titular,
        string PrecioHtml, string PrecioTexto, string LlamadaTienda);

    public static CorreoSalida Construir(string tipo, DatosCambioOferta d, string sitioUrl)
    {
        string nombre = d.Name ?? "una prenda que sigues";

        Aviso aviso = tipo switch
        {
            "precio.bajo" => new Aviso(
                Asunto: $"Bajó {d.DiscountPct}% · {nombre}",
                Etiqueta: $"Bajó {d.DiscountPct}%",
                Color: "#2f6b4f",
                Titular: "La prenda que sigues bajó de precio",
                PrecioHtml:
                    $"""
                    <span style="font-family:{Serif};font-size:16px;color:{Suave};text-decoration:line-through">{Pesos(d.PreviousPrice)}</span>
                    <span style="font-family:{Serif};font-size:34px;font-weight:700;color:{Tinta};padding-left:10px">{Pesos(d.NewPrice)}</span>
                    """,
                PrecioTexto: $"Antes {Pesos(d.PreviousPrice)} -> Ahora {Pesos(d.NewPrice)} ({d.DiscountPct}% menos)",
                LlamadaTienda: "Comprar en"),

            "oferta.agotada" => new Aviso(
                Asunto: $"Se agotó · {nombre}",
                Etiqueta: "Se agotó",
                Color: "#b23a2b",
                Titular: "La prenda que sigues se agotó",
                PrecioHtml:
                    $"""
                    <span style="font-size:14px;color:{Suave}">Último precio visto</span>
                    <span style="font-family:{Serif};font-size:26px;font-weight:700;color:{Tinta};padding-left:10px">{Pesos(d.LastPrice)}</span>
                    """,
                PrecioTexto: $"Estaba a {Pesos(d.LastPrice)} cuando dejo de estar disponible.",
                LlamadaTienda: "Revisar en"),

            "oferta.repuesta" => new Aviso(
                Asunto: $"Volvió · {nombre}",
                Etiqueta: "Volvió",
                Color: "#1e4a85",
                Titular: "La prenda que sigues volvió a estar disponible",
                PrecioHtml:
                    $"""
                    <span style="font-size:14px;color:{Suave}">Disponible a</span>
                    <span style="font-family:{Serif};font-size:34px;font-weight:700;color:{Tinta};padding-left:10px">{Pesos(d.Price)}</span>
                    """,
                PrecioTexto: $"Disponible otra vez a {Pesos(d.Price)}.",
                LlamadaTienda: "Comprar en"),

            _ => throw new ArgumentOutOfRangeException(nameof(tipo), tipo, "tipo sin plantilla")
        };

        return Cuerpo(aviso, d, nombre, sitioUrl);
    }

    // El mismo correo con una prenda inventada, para mostrar como se ve cada
    // tipo sin esperar a que cambie una oferta. No se envia a nadie.
    public static CorreoSalida Ejemplo(string tipo, string sitioUrl)
    {
        var datos = new DatosCambioOferta(
            ProductId: 1,
            Slug: null,
            Name: "Polera Básica Hombre Manga Corta 100% Algodón",
            Image: null,
            Store: "Falabella",
            Url: null,
            PreviousPrice: 19990,
            NewPrice: 13990,
            DiscountPct: 30,
            LastPrice: 13990,
            Price: 14990);
        var correo = tipo == "cuenta.creada" ? Bienvenida(sitioUrl) : Construir(tipo, datos, sitioUrl);
        return correo with { Para = "ejemplo@cachaelprecio.cl" };
    }

    // El correo de bienvenida: sale cuando alguien crea su cuenta con Google
    // (evento cuenta.creada del topico cep-cuentas). Mismo marco que los avisos.
    public static CorreoSalida Bienvenida(string sitioUrl)
    {
        const string Verde = "#2f6b4f";
        string sitio = WebUtility.HtmlEncode(sitioUrl);
        string Paso(string numero, string titulo, string texto) =>
            $"""
            <tr><td style="padding:6px 34px">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
                <td width="34" valign="top" style="font-family:{Serif};font-size:17px;font-weight:700;color:{Verde}">{numero}</td>
                <td style="font-size:14px;line-height:1.5;color:{Tinta}"><strong>{titulo}</strong><br>
                  <span style="color:{Suave}">{texto}</span></td>
              </tr></table>
            </td></tr>
            """;

        string html =
            $"""
            <!doctype html>
            <html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
            <body style="margin:0;padding:0;background:{Fondo}">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{Fondo};font-family:{Sans};color:{Tinta}">
              <tr><td align="center" style="padding:28px 12px">
                <table role="presentation" width="560" cellpadding="0" cellspacing="0" style="width:560px;max-width:100%">
                  <tr><td style="padding:0 6px 16px">
                    <span style="font-family:{Serif};font-size:19px;font-weight:700;letter-spacing:.2px;color:{Tinta}">Cacha el Precio</span>
                    <span style="color:{Suave};font-size:13px"> · el descuento real, no el inflado</span>
                  </td></tr>
                  <tr><td style="background:#ffffff;border-radius:16px;border:1px solid {Linea};overflow:hidden">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                      <tr><td style="height:4px;background:{Verde};font-size:0;line-height:0">&nbsp;</td></tr>
                      <tr><td style="padding:30px 34px 10px">
                        <span style="display:inline-block;padding:5px 12px;border-radius:999px;background:{Verde};
                              color:#ffffff;font-size:12px;font-weight:700;letter-spacing:.4px;text-transform:uppercase">Bienvenida</span>
                        <h1 style="margin:16px 0 8px;font-family:{Serif};font-size:25px;line-height:1.25;font-weight:700;color:{Tinta}">Ya tienes tu cuenta en Cacha el Precio</h1>
                        <p style="margin:0 0 14px;font-size:14px;line-height:1.55;color:{Suave}">
                          Comparamos el precio de la misma prenda en varias tiendas chilenas y guardamos su historial,
                          para que sepas si un descuento es real o está inflado.
                        </p>
                      </td></tr>
                      {Paso("1", "Busca una prenda", "La ves en todas las tiendas que la venden, de la más barata a la más cara.")}
                      {Paso("2", "Mira su historial", "La ficha te dice si el precio de hoy está bajo, dentro o sobre lo habitual.")}
                      {Paso("3", "Márcala como deseada", "Te avisamos por correo si baja 10% o más, si se agota o si vuelve.")}
                      <tr><td align="center" style="padding:24px 28px 32px">
                        <a href="{sitio}" style="display:inline-block;padding:13px 22px;border-radius:9px;
                           background:{Carbon};color:{Fondo};font-family:{Serif};font-weight:700;font-size:14px;text-decoration:none">Ir a Cacha el Precio</a>
                      </td></tr>
                    </table>
                  </td></tr>
                  <tr><td style="padding:18px 10px 0;font-size:12px;line-height:1.6;color:{SuaveClaro}">
                    Recibes este correo una sola vez, porque acabas de crear tu cuenta con Google.
                  </td></tr>
                </table>
              </td></tr>
            </table>
            </body></html>
            """;

        string texto =
            $"""
            Ya tienes tu cuenta en Cacha el Precio.

            1. Busca una prenda: la ves en todas las tiendas que la venden.
            2. Mira su historial: la ficha te dice si el precio de hoy está bajo, dentro o sobre lo habitual.
            3. Márcala como deseada: te avisamos si baja 10% o más, si se agota o si vuelve.

            {sitioUrl}

            Recibes este correo una sola vez, porque acabas de crear tu cuenta con Google.
            """;

        return new CorreoSalida("", "Te damos la bienvenida a Cacha el Precio", html, texto);
    }

    private static CorreoSalida Cuerpo(Aviso a, DatosCambioOferta d, string nombre, string sitioUrl)
    {
        string detalle = d.Slug is null ? sitioUrl : $"{sitioUrl}/producto/{d.Slug}";
        string tienda = Tienda(d.Store);
        string nombreHtml = WebUtility.HtmlEncode(nombre);

        string imagen = d.Image is null
            ? ""
            : $"""
              <tr><td style="padding:0 34px 10px" align="center">
                <img src="{WebUtility.HtmlEncode(d.Image)}" alt="{nombreHtml}" width="240"
                     style="display:block;width:240px;max-width:100%;height:auto;border-radius:12px;border:1px solid {Linea}" />
              </td></tr>
              """;

        string botonTienda = d.Url is null
            ? ""
            : $"""
              <td style="padding:0 5px">
                <a href="{WebUtility.HtmlEncode(d.Url)}" style="display:inline-block;padding:13px 22px;border-radius:9px;
                   background:{Carbon};color:{Fondo};font-family:{Serif};font-weight:700;font-size:14px;text-decoration:none">{a.LlamadaTienda} {tienda}</a>
              </td>
              """;

        string html =
            $"""
            <!doctype html>
            <html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
            <body style="margin:0;padding:0;background:{Fondo}">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{Fondo};font-family:{Sans};color:{Tinta}">
              <tr><td align="center" style="padding:28px 12px">
                <table role="presentation" width="560" cellpadding="0" cellspacing="0" style="width:560px;max-width:100%">
                  <tr><td style="padding:0 6px 16px">
                    <span style="font-family:{Serif};font-size:19px;font-weight:700;letter-spacing:.2px;color:{Tinta}">Cacha el Precio</span>
                    <span style="color:{Suave};font-size:13px"> · el descuento real, no el inflado</span>
                  </td></tr>
                  <tr><td style="background:#ffffff;border-radius:16px;border:1px solid {Linea};overflow:hidden">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                      <tr><td style="height:4px;background:{a.Color};font-size:0;line-height:0">&nbsp;</td></tr>
                      <tr><td style="padding:30px 34px 0">
                        <span style="display:inline-block;padding:5px 12px;border-radius:999px;background:{a.Color};
                              color:#ffffff;font-size:12px;font-weight:700;letter-spacing:.4px;text-transform:uppercase">{a.Etiqueta}</span>
                        <p style="margin:18px 0 6px;font-size:13px;letter-spacing:.3px;text-transform:uppercase;color:{SuaveClaro}">{a.Titular}</p>
                        <h1 style="margin:0 0 20px;font-family:{Serif};font-size:27px;line-height:1.2;font-weight:700;color:{Tinta}">{nombreHtml}</h1>
                      </td></tr>
                      {imagen}
                      <tr><td style="padding:12px 34px 4px">
                        <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                               style="background:{Fondo};border-radius:12px">
                          <tr><td style="padding:18px 20px">
                            {a.PrecioHtml}
                            <div style="font-size:13px;color:{Suave};padding-top:6px">en {tienda}</div>
                          </td></tr>
                        </table>
                      </td></tr>
                      <tr><td align="center" style="padding:24px 30px 32px">
                        <table role="presentation" cellpadding="0" cellspacing="0"><tr>
                          {botonTienda}
                          <td style="padding:0 5px">
                            <a href="{WebUtility.HtmlEncode(detalle)}" style="display:inline-block;padding:12px 20px;border-radius:9px;
                               border:1px solid {Carbon};color:{Carbon};font-weight:600;font-size:14px;text-decoration:none">Ver el historial de precios</a>
                          </td>
                        </tr></table>
                      </td></tr>
                    </table>
                  </td></tr>
                  <tr><td style="padding:18px 10px 0;font-size:12px;line-height:1.6;color:{SuaveClaro}">
                    Recibes este aviso porque marcaste esta prenda como deseada en Cacha el Precio.
                    Para dejar de recibirlo, quítala de tus deseados en <a href="{WebUtility.HtmlEncode(detalle)}" style="color:{Suave}">su ficha</a>.
                  </td></tr>
                </table>
              </td></tr>
            </table>
            </body></html>
            """;

        string texto =
            $"""
            {a.Titular}: {nombre}

            {a.PrecioTexto}
            Tienda: {tienda}

            Ver el historial de precios: {detalle}
            {(d.Url is null ? "" : $"{a.LlamadaTienda} {tienda}: {d.Url}")}

            Recibes esto porque marcaste esta prenda como deseada en Cacha el Precio.
            """;

        return new CorreoSalida("", a.Asunto, html, texto);
    }

    // "falabella" -> "Falabella"; sin tienda, un generico.
    private static string Tienda(string? store) =>
        string.IsNullOrWhiteSpace(store) ? "la tienda" : Clp.TextInfo.ToTitleCase(store.ToLower(Clp));

    private static string Pesos(int? valor) =>
        valor is null ? "—" : "$" + valor.Value.ToString("N0", Clp);
}
