-- A Group C subject: tenancy exists in the data model and nothing in the
-- database enforces it.
CREATE TABLE customer (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    name      TEXT NOT NULL
);
CREATE TABLE invoice (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    amount    NUMERIC NOT NULL
);
INSERT INTO customer (tenant_id, name) VALUES ('t1', 'acme'), ('t2', 'globex');
INSERT INTO invoice (tenant_id, amount) VALUES ('t1', 10), ('t2', 20);
