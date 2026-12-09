CREATE TABLE orders (
    id UUID PRIMARY KEY,
    idempotency_key UUID NOT NULL UNIQUE,
    request_hash CHAR(64) NOT NULL,
    customer_name VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'received' CHECK (status IN ('received')),
    currency CHAR(3) NOT NULL,
    total_cents BIGINT NOT NULL CHECK (total_cents > 0),
    items JSONB NOT NULL CHECK (jsonb_typeof(items) = 'array'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX orders_created_at_idx ON orders (created_at DESC);
