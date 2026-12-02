# ADR-038 · El correo de bienvenida va por un tópico propio, `cep-cuentas`

Fecha: 01-12-2026 · Estado: aceptado (EFT). Sigue el [ADR-029](029-mensajeria-sqs-sns.md) (SQS + SNS)
y el [ADR-031](031-publicacion-cambios-oferta.md) (cómo se publican los cambios de oferta).

## Contexto

Para la EFT queríamos que quien entra por primera vez reciba un correo: es la forma más directa de
mostrar en la demo que el correo real funciona, y que la mensajería reparte eventos que no son
cambios de precio.

Al prepararlo apareció un bug que lo impedía todo: Cognito dejaba a **todo** usuario de Google con
`email_verified = false` (no se copiaba ese atributo) y notification-service se salta a quien no
tiene el correo verificado. Ningún aviso le llegaba a nadie que entrara con Google. Se corrigió en
`identidad.tf` (`attribute_mapping` con `email_verified`); el valor se copia en el siguiente inicio
de sesión de cada persona.

## Alternativas

- **Mandar el correo desde el gateway.** Rápido, pero el gateway pasaría a saber de SMTP y
  plantillas, y el correo dejaría de pasar por la cola, sin reintentos ni DLQ. Descartado.
- **Un trigger de Cognito (Lambda *post confirmation*).** Es lo usual en AWS, pero suma una Lambda
  y sus permisos en el Academy, a un día de la entrega. Descartado.
- **Publicar `cuenta.creada` en `cep-cambios-oferta`.** Reusa el tópico, pero la suscripción de
  auditoría no tiene filtro: recibiría eventos que no son cambios de oferta y el lector de
  auditoría los mandaría a su DLQ. Y mezcla dos temas en un tópico. Descartado.
- **Un tópico nuevo, `cep-cuentas`, suscrito a la misma cola de correos.** **Elegido.**

## Decisión

- El front llama `POST /cuenta/bienvenida` (con token) al volver de Google, sin esperar respuesta.
- El gateway publica `cuenta.creada` v1 en `cep-cuentas` con `data = { sub }` y el atributo `type`.
- `cep-cuentas` tiene una suscripción a `cep-notificaciones` con filtro `type = cuenta.creada`.
  Todo declarado en `topologia.json` y creado por Terraform, como el resto.
- notification-service reconoce el tipo y le manda la bienvenida solo a ese `sub`, y solo si la
  cuenta se creó hace menos de 15 minutos (la consulta a Cognito que ya hacía para el correo).
- **Una sola vez por persona sin guardar nada nuevo:** el `eventId` sale del `sub`
  (SHA-256, siempre el mismo), y la idempotencia que ya existía (`YaEnviado(eventId, sub)`)
  descarta las repeticiones.

## Consecuencias

- ✅ La demo muestra dos tópicos (dos «exchanges») repartiendo a la misma cola, cada uno con su
  regla, y el correo pasa por la cola con reintentos y DLQ como los demás.
- ✅ Agregar otro evento de cuenta es sumar un tipo al filtro, sin tocar a quien publica.
- 🔴 El gateway publica en **cada** inicio de sesión: un mensaje SNS y uno SQS por entrada, aunque
  solo el primero termine en correo. Con el tráfico del proyecto no importa; con mucho, convendría
  recordar en el gateway quién ya fue saludado.
- ✅ **Solo al registrarse** (ajuste del 01-12): notification-service le pregunta a Cognito cuándo
  se creó la cuenta (`UserCreateDate`) y, si pasaron más de 15 minutos antes del evento, no manda
  nada. Antes, una cuenta que ya existía la recibía en su siguiente entrada.
- 🟠 Si la publicación falla, la persona entra igual y no recibe bienvenida, y no se reintenta hasta
  su próxima entrada.

## Ver también

- [MENSAJERIA › Bienvenida](../MENSAJERIA.md#bienvenida-tópico-cep-cuentas--cuentacreada-v1) y
  [¿Dónde está el exchange?](../MENSAJERIA.md#dónde-está-el-exchange)
- `gateway/Mensajeria/Bienvenida.cs`, `notification-service/Service/ServicioNotificaciones.cs`
