# Demostración reproducible para el curso

Usar una base de pruebas/demo y `SHOPIFY_MODE=simulator`. Crear esquema y seed según README.
Abrir React, Swagger y http://localhost:9000/storefront. No usar Shopify real para inyectar fallos.

1. **Éxito:** cambiar un precio y observar PENDIENTE/ENVIANDO → SINCRONIZADO, histórico y
   versión confirmada. El storefront externo debe mostrar el nuevo precio.
2. **Duplicado:** repetir desde Postman el mismo PUT con idéntico cuerpo y clave. Debe
   devolver el mismo id_operacion y no añadir otra fila al historial.
3. **Concurrencia:** dos PUT con claves diferentes y la misma versión esperada; uno se
   acepta y el otro devuelve 409. Recargar antes de hacer un nuevo cambio.
4. **429 o 503 sin efecto:** preparar el fallo desde React y cambiar un precio. Debe
   registrar REINTENTO y después confirmar, respetando backoff/Retry-After.
5. **Timeout después de aplicar:** preparar timeout_after y cambiar un precio. La tienda
   ya muestra el efecto; el worker registra INCIERTO y luego lo confirma por lectura.
6. **Orden 100 → 120 → 90:** sincronizar 100. Preparar slow de 6 segundos, cambiar a 120,
   esperar que aparezca INCIERTO y guardar 90 con la versión actual. 90 queda pendiente
   hasta que se resuelva 120; el resultado final debe ser 90. Conservar los intentos como evidencia.
7. **Servicio gRPC caído:** detener el proceso sync. Un PUT válido sigue retornando 202,
   con notificacion_grpc pendiente y una operación durable. Reiniciar sync y observar recuperación.
8. **Timeout sin efecto:** timeout_before no aplica el precio. El resultado queda INCIERTO
   y bloquea escrituras posteriores. Agotado el máximo, React permite pedir otra lectura.
   No inventar éxito ni repetir una escritura desconocida; explicar la intervención pendiente.

Las pruebas automatizadas reproducen estos casos sobre PostgreSQL 18, gRPC real y un
servidor HTTP del simulador. /api/v1/operaciones/{id}/intentos muestra los estados sin SQL
manual. Para otra demostración limpia, usar una base demo nueva; no borrar datos de la base
existente de Rodrigo. El simulador tiene memoria volátil, mientras que la cola SQL persiste.
