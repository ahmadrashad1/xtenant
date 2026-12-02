-- Tenancy on a column name the default candidate list does not contain.
CREATE TABLE ledger (
    id         SERIAL PRIMARY KEY,
    account_id TEXT NOT NULL,
    amount     NUMERIC NOT NULL
);
INSERT INTO ledger (account_id, amount) VALUES ('a1', 10), ('a2', 20);
