import os
import socket
import threading
import time
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
import pytest
import uvicorn
from app.main import create_app
from fastapi.testclient import TestClient
from psycopg import sql
from simulator.main import create_app as create_simulator
from sync_service.engine import SyncEngine
from sync_service.server import build_server
from sync_service.shopify import ShopifyAdapter

from shared.db import make_pool, schema_sql
from shared.repository import Repository
from shared.settings import Settings


@pytest.fixture
def repository():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Falta TEST_DATABASE_URL de una base de pruebas dedicada")
    schema = "test_" + uuid4().hex
    with psycopg.connect(url, connect_timeout=3) as c:
        c.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        c.execute(schema_sql(schema))
    pool = make_pool(url, schema=schema)
    pool.open(wait=True, timeout=5)
    try:
        with pool.connection() as c:
            c.execute((Path(__file__).resolve().parents[1] / "database/seed.sql").read_text(encoding="utf-8"))
        yield Repository(pool)
    finally:
        pool.close()
        with psycopg.connect(url, connect_timeout=3) as c:
            c.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture
def product(repository):
    return repository.products()[0]


@pytest.fixture
def rpc_target(repository):
    server, port = build_server(repository, "127.0.0.1:0")
    server.start()
    try:
        yield f"127.0.0.1:{port}"
    finally:
        server.stop(1).wait()


@pytest.fixture
def client(repository, rpc_target):
    settings = Settings(_env_file=None, grpc_target=rpc_target)
    with TestClient(create_app(settings, repository)) as client:
        yield client


@pytest.fixture
def live_simulator():
    application = create_simulator()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(application, log_level="error", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.01)
    if not server.started:
        raise RuntimeError("Simulador de pruebas no pudo arrancar")
    try:
        yield f"http://127.0.0.1:{port}", application
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()


@pytest.fixture
def engine(repository, live_simulator):
    url, _ = live_simulator
    settings = Settings(
        _env_file=None,
        simulator_url=url,
        shopify_timeout_seconds=0.15,
        sync_retry_seconds=0.02,
        sync_max_attempts=5,
    )
    with httpx.Client(timeout=settings.shopify_timeout_seconds, trust_env=False) as client:
        yield SyncEngine(repository, ShopifyAdapter(settings, client), settings)
