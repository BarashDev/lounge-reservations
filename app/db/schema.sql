CREATE TABLE IF NOT EXISTS quotas (
    id        TEXT PRIMARY KEY,
    remaining INTEGER NOT NULL CHECK (remaining >= 0)
);

CREATE TABLE IF NOT EXISTS reservations (
    id              UUID PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    -- Резерв вставляется раньше, чем проверяется квота, поэтому внешний ключ
    -- проверяется только при COMMIT.
    quota_id        TEXT NOT NULL REFERENCES quotas (id) DEFERRABLE INITIALLY DEFERRED,
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
