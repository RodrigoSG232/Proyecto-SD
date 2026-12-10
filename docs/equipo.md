# Reparto entre cinco integrantes

| Integrante | Área | Próximo incremento propio |
| --- | --- | --- |
| Rodrigo | REST y arquitectura | Revisar contratos con el equipo y mejorar OpenAPI/validaciones |
| Angel | gRPC y sincronización | Revisar política de bloqueo, recuperación y operaciones inciertas |
| Dante | Shopify y simulador | Validar adaptador en productos de prueba y ampliar escenarios remotos |
| Max | React | Probar experiencia de edición/conflicto/reintento, accesibilidad y paginación |
| Cristian | PostgreSQL y pruebas | Revisar esquema exportado, ejecución en cada equipo y escenarios de integración |

Los cinco revisan cambios de esquema/contrato antes de integrar. Cada uno añade pruebas
de su componente. La base corregida ya incluye una implementación de referencia ejecutable;
las tareas futuras deben partir de ella y no de orders.proto ni del servicio de pedidos.

Orden: clonar, configurar .env propio, preparar PostgreSQL 18 local, importar esquema si la
base es nueva, generar protobuf, ejecutar pruebas y levantar simulador/gRPC/REST/React.
Compartir el PDF del profesor y la colección Postman. Acceso Shopify Dev Dashboard no
configura automáticamente el token en la computadora: el responsable lo agrega por privado
al .env. No incluirlo en Git ni en un prefijo VITE_.

Hito 1: contratos y diagramas en contracts/docs. Hito 2: recorrido local REST/gRPC/GraphQL.
Hito 3: fallos y reintentos del simulador. Hito 4: cada integrante explica sus decisiones,
límites y prueba de fallo; REST en la frontera pública y gRPC tipado entre servicios.
