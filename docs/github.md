# Configuración del equipo en GitHub

## Repositorio

Crea un repositorio vacío en la organización o cuenta acordada. Revisa `git status`, el diff y los archivos ignorados antes del primer commit. Sigue los comandos del README para conectar `origin`. No se ha creado un remoto ni se han enviado commits desde esta preparación.

## Colaboradores y protección

Invita a los integrantes con el permiso mínimo que necesiten. En Settings → Rules / Branches, protege la rama base con:

- Pull request obligatorio y al menos una aprobación.
- Checks `backend`, `frontend` y `containers` de CI obligatorios, después de su primera ejecución.
- Comentarios de revisión resueltos antes de fusionar.
- Bloqueo de force push y eliminación de la rama base.

La disponibilidad de reglas depende del plan y visibilidad del repositorio. Agrega CODEOWNERS cuando el equipo confirme sus usuarios reales. No se incluyen responsables ficticios ni reglas que bloqueen PRs sin un equipo definido.

## Integración continua

El workflow `.github/workflows/ci.yml` corre en PRs, pushes a main/master/develop y manualmente. Instala lockfiles, genera protobuf, comprueba lint/formato, ejecuta pruebas con PostgreSQL 18, compila React y arranca los contenedores. No necesita secrets Shopify; las pruebas de su adaptador usan transporte HTTP simulado.

Mantén los tokens reales fuera de Git. Si en el futuro se autoriza una prueba en tienda de desarrollo, configura secrets separados en GitHub y evita ejecutar esa prueba con credenciales en PRs de forks.

## Coordinación

Usa un issue por incremento del backlog, vincula el PR y registra criterios de aceptación. Para cambios de contrato, acuerda compatibilidad y orden de actualización de consumidores. Mantén `main` ejecutable; usa PRs pequeños y revisión cruzada. No hay licencia añadida: el equipo debe acordar los términos antes de redistribuir públicamente.
