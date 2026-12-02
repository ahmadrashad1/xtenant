"""Throwaway Postgres for the suite.

A test run must never inherit state, so each session creates its own database,
applies a known schema, and drops it at the end. The server itself comes from
`repro/docker-compose.yml` unless `XTENANT_TEST_DSN` points at one already
running.

Identity is applied by `set_config(key, value, is_local)`. The default is
transaction-local (ruling PF-2) because that is what a correct application
does; `pg_as_session` applies it session-wide instead, which is the shape the
pooled-connection fault reproduces.

Roles are entered with `SET ROLE` rather than by connecting as them, so no
passwords are needed. RLS and the `BYPASSRLS` attribute are both evaluated
against the current role, so this is faithful.
"""

from __future__ import annotations

import contextlib
import os
import pathlib
import subprocess
import time

import psycopg
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMPOSE = ROOT / "repro" / "docker-compose.yml"
FIXTURE_SQL = ROOT / "tests" / "fixtures" / "minimal_rls.sql"
NO_RLS_SQL = ROOT / "tests" / "fixtures" / "no_rls.sql"
NO_RLS_DB = f"xtenant_norls_{os.getpid()}"
ADMIN_DSN = os.environ.get(
    "XTENANT_TEST_DSN",
    "postgresql://postgres:xtenant@127.0.0.1:55432/postgres",
)
TEST_DB = f"xtenant_test_{os.getpid()}"


def _server_ready(dsn: str, timeout: float = 60.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with psycopg.connect(dsn, connect_timeout=3):
                return True
        except psycopg.OperationalError:
            time.sleep(1.0)
    return False


#: Ways to get a server, tried in order. docker-compose is first because the
#: compose file is the portable, documented form; podman is the fallback for
#: hosts where the docker daemon is not running (ruling T2-1).
_LAUNCHERS = (
    ["docker", "compose", "-f", str(COMPOSE), "up", "-d"],
    ["podman", "run", "-d", "--rm", "--name", "xtenant-pg",
     "-p", "127.0.0.1:55432:5432", "-e", "POSTGRES_PASSWORD=xtenant",
     "docker.io/library/postgres:17"],
)


@pytest.fixture(scope="session")
def pg_server() -> str:
    """Admin DSN of a reachable server, starting a container if needed."""
    if _server_ready(ADMIN_DSN, timeout=3.0):
        return ADMIN_DSN
    if os.environ.get("XTENANT_TEST_DSN"):
        pytest.skip(f"XTENANT_TEST_DSN set but unreachable: {ADMIN_DSN}")
    for launcher in _LAUNCHERS:
        if subprocess.run(launcher, capture_output=True).returncode == 0:
            if _server_ready(ADMIN_DSN):
                return ADMIN_DSN
    pytest.skip("no container runtime could start the test Postgres")


@contextlib.contextmanager
def _throwaway_db(server: str, name: str, sql: pathlib.Path):
    """Create `name`, apply `sql`, yield its DSN, then drop it."""
    with psycopg.connect(server, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}"')
        c.execute(f'CREATE DATABASE "{name}"')
    dsn = server.rsplit("/", 1)[0] + "/" + name
    try:
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute(sql.read_text())
        yield dsn
    finally:
        with psycopg.connect(server, autocommit=True) as c:
            c.execute(
                "select pg_terminate_backend(pid) from pg_stat_activity "
                "where datname = %s", (name,))
            c.execute(f'DROP DATABASE IF EXISTS "{name}"')


@pytest.fixture(scope="session")
def pg_dsn(pg_server: str) -> str:
    """DSN of a fresh database carrying the known RLS shapes."""
    with _throwaway_db(pg_server, TEST_DB, FIXTURE_SQL) as dsn:
        yield dsn


@pytest.fixture(scope="session")
def pg_no_rls_dsn(pg_server: str) -> str:
    """DSN of a Group C subject: tenant columns, no database enforcement."""
    with _throwaway_db(pg_server, NO_RLS_DB, NO_RLS_SQL) as dsn:
        yield dsn


@pytest.fixture
def pg_no_rls(pg_no_rls_dsn: str):
    with psycopg.connect(pg_no_rls_dsn) as conn:
        yield conn


@pytest.fixture
def pg(pg_dsn: str):
    """Owner-level connection, for reading catalogues."""
    with psycopg.connect(pg_dsn) as conn:
        yield conn


def _connect_as(dsn: str, role: str, context: dict[str, str], is_local: bool):
    @contextlib.contextmanager
    def _cm():
        with psycopg.connect(dsn) as conn:
            if role:
                conn.execute(f'SET ROLE "{role}"')
            for key, value in context.items():
                conn.execute("select set_config(%s, %s, %s)",
                             (key, value, is_local))
            if not is_local:
                # A non-LOCAL set made inside a transaction is undone when that
                # transaction rolls back, so it must be committed to actually
                # outlive it -- which is exactly how a pooled connection ends up
                # carrying one request's identity into the next.
                conn.commit()
            try:
                yield conn
            finally:
                conn.rollback()
    return _cm()


@pytest.fixture
def pg_as(pg_dsn: str):
    """Factory: `pg_as(role, context)` -> connection, identity transaction-local.

    A factory rather than a parameterised fixture (ruling PF-1), because pytest
    fixtures cannot take arguments at the call site.
    """
    def make(role: str, context: dict[str, str]):
        return _connect_as(pg_dsn, role, context, is_local=True)
    return make


@pytest.fixture
def pg_factory(pg_as):
    """The name the probe tasks use for the `pg_as` connection factory."""
    return pg_as


@pytest.fixture
def pg_as_session(pg_dsn: str):
    """Factory with session-scoped identity: the pooled-connection shape."""
    def make(role: str, context: dict[str, str]):
        return _connect_as(pg_dsn, role, context, is_local=False)
    return make


OTHER_COLUMN_DB = f"xtenant_othercol_{os.getpid()}"
OTHER_COLUMN_SQL = ROOT / "tests" / "fixtures" / "other_tenant_column.sql"


@pytest.fixture(scope="session")
def pg_other_column_dsn(pg_server: str) -> str:
    """A subject whose tenant column is not one of the usual three names."""
    with _throwaway_db(pg_server, OTHER_COLUMN_DB, OTHER_COLUMN_SQL) as dsn:
        yield dsn


@pytest.fixture
def pg_other_column(pg_other_column_dsn: str):
    with psycopg.connect(pg_other_column_dsn) as conn:
        yield conn
