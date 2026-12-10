# Trabajo colaborativo

Cada integrante crea un issue con criterios de aceptación, trabaja en una rama y abre un
pull request hacia `main`. Revisar entre compañeros antes de fusionar y mantener CI verde.

```powershell
git switch main
git pull --ff-only
git switch -c feat/descripcion
```

Rodrigo: REST y arquitectura. Angel: gRPC y worker. Dante: Shopify y simulador. Max:
React. Cristian: PostgreSQL y pruebas de integración. Cada integrante prueba su propio
componente; Cristian coordina las pruebas del conjunto, no asume todas las pruebas.

Contratos y esquema se revisan juntos antes de modificar consumidores. Los números
protobuf no se reutilizan. IDs BIGINT van como cadenas JSON; dinero va como cadena decimal.
Un cambio de estado o política de reintentos debe reflejarse en API, UI y pruebas.

No versionar `.env`, tokens, contraseñas ni dumps con datos reales. `.env.example` contiene
solo ejemplos. Revisar `git diff --cached` antes de cada commit. No ejecutar mutaciones
Shopify reales desde CI ni probar todos sobre el mismo producto sin coordinación.

La base existente de cuatro tablas es la referencia. No ejecutar scripts DROP ni migrar
desde el prototipo de pedidos. Para cambios futuros de esquema, añadir migraciones
revisadas, respaldar datos y acordar compatibilidad entre los dos servicios.

Checks locales: `scripts/check.ps1`; con cambios de datos/worker, también `-Integration`
usando una base dedicada. Adjuntar evidencia de duplicados, versiones y fallos cuando aplique.

El propietario invita usuarios reales y protege main con PR, una aprobación y checks
backend/frontend/containers después de su primera ejecución. No usar force push.
No se añade una licencia sin acuerdo del equipo.
