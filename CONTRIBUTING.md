# Colaborar en Chaski Food

1. Crea o toma un issue con criterios de aceptación y asigna responsable.
2. Actualiza la rama base: `git switch main` y `git pull --ff-only`.
3. Crea una rama: `git switch -c feat/123-descripcion`.
4. Implementa un incremento pequeño. Coordina los cambios en `proto/` antes de modificar consumidores.
5. Ejecuta `scripts/check.ps1`; para cambios de persistencia o gRPC, ejecuta también integración.
6. Versiona código, contratos, migraciones y lockfiles. Revisa `git diff --cached` antes del commit.
7. Abre un PR, vincula el issue y pide al menos una revisión de otro integrante.
8. Fusiona con squash cuando CI pase y se resuelvan los comentarios.

Si el equipo conserva `master`, sustituye `main` en estos comandos. No subas `.env`, `.venv`, `node_modules`, stubs generados ni contraseñas. `.env.example` debe contener solo valores de desarrollo y marcadores de posición.

Convención de commits: `feat:`, `fix:`, `docs:`, `test:`, `refactor:` o `chore:` seguidos de un resumen concreto.

Para migraciones: añade `002_descripcion.sql`, `003_...`; no edites una migración ya aplicada. El ejecutor verifica checksum y realiza todos los cambios pendientes en una transacción. Respalda los datos antes de cambios destructivos; no existe rollback automático.

Para protobuf: conserva números de campos publicados, reserva números eliminados y usa una nueva versión de paquete para cambios incompatibles. Los consumidores se compilan contra el mismo contrato en CI.

Distribución inicial sugerida por áreas, con revisión cruzada:

| Área | Trabajo |
| --- | --- |
| Frontend | Experiencia React, accesibilidad y manejo de errores |
| API y Shopify | Validación HTTP, catálogo y autenticación futura |
| Pedidos y datos | Contrato gRPC, transacciones y migraciones |
| Integración | CI, escenarios de fallo, observabilidad y documentación |

La asignación de personas y permisos se acuerda en GitHub; este proyecto no presupone integrantes.
