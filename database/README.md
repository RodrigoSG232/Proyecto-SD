# Esquema de referencia

`schema.sql` conserva el dump schema-only entregado por Rodrigo (PostgreSQL 18.4).
Contiene únicamente las cuatro tablas de precios/sincronización, sus identidades, claves,
checks e índices. No contiene INSERT/COPY de registros ni propietarios/privilegios.

La base ya existente no necesita restaurarse. `scripts/manage_db.py init` importa solo en
una base vacía y conserva una base que ya tenga las cuatro tablas. Las diferencias futuras
de esquema deben revisarse, no resolverse recreando tablas.

`seed.sql` crea dos productos categoría DEMO con GIDs sintéticos para el simulador. No
reemplaza filas existentes (ON CONFLICT DO NOTHING). El comando seed-demo solo funciona
en modo simulator y el adaptador real rechaza productos DEMO. No copiar credenciales ni
datos personales al repositorio.

`updated_at DEFAULT now()` no actualiza automáticamente al modificar filas: el código
lo establece explícitamente. Los bloqueos y transacciones se implementan en el repositorio
y en el worker, usando las restricciones ya existentes como defensa de integridad.
