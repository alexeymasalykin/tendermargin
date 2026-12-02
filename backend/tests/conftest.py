import os

# Must be set before app imports so settings picks it up
os.environ.setdefault("JWT_SECRET", "test-secret-for-tests-only")
os.environ["UPLOAD_DIR"] = "/tmp/tendermargin_test"

import pytest_asyncio
from typing import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.main import app
from app.deps import limiter
from app.database import Base, get_db

# Disable rate limiting in tests to avoid cross-test interference
limiter.enabled = False

# Use in-memory SQLite for tests (async)
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine, monkeypatch):
    import app.database as db_module

    Session = async_sessionmaker(db_engine, expire_on_commit=False)
    monkeypatch.setattr(db_module, "AsyncSessionLocal", Session)
    async with Session() as session:
        yield session


@pytest_asyncio.fixture(scope="function")
async def client(db_session: AsyncSession):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="function")
async def auth_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        await c.post("/api/v1/auth/register", json={
            "email": "user@test.com", "password": "TestPass1!", "name": "Test User"
        })
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="function")
async def other_auth_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        await c.post("/api/v1/auth/register", json={
            "email": "other@test.com", "password": "TestPass1!", "name": "Other User"
        })
        yield c
    app.dependency_overrides.clear()
