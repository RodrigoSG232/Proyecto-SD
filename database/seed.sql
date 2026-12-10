-- SOLO productos sintéticos para el simulador. Nunca reemplaza datos existentes.
INSERT INTO productos
    (nombre,descripcion,categoria,shopify_product_id,shopify_variant_id,
     precio_actual,precio_sincronizado,moneda,version_sincronizada)
VALUES
    ('Lomo saltado DEMO','Producto de prueba del simulador','DEMO',
     'gid://shopify/Product/900000001','gid://shopify/ProductVariant/900000011',28.00,28.00,'PEN',1),
    ('Ají de gallina DEMO','Producto de prueba del simulador','DEMO',
     'gid://shopify/Product/900000002','gid://shopify/ProductVariant/900000012',24.00,24.00,'PEN',1)
ON CONFLICT (shopify_variant_id) DO NOTHING;
