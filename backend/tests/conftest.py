from __future__ import annotations

import asyncio
import io
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.config import settings
from app.db.database import init_db
from app.main import app


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "database_path", tmp_path / "data" / "test.db")
    settings.images_dir.mkdir(parents=True, exist_ok=True)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(init_db())


@pytest.fixture
async def client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as instance:
        yield instance

    # Drain background generation work while the test event loop is alive.
    from app.core.jobs import BROKERS, CANCELS, RECENT_BROKERS, TASKS, reset_slots

    for task in list(TASKS.values()):
        if not task.done():
            task.cancel()
            try:
                await task
            except BaseException:
                pass
    TASKS.clear()
    BROKERS.clear()
    CANCELS.clear()
    RECENT_BROKERS.clear()
    reset_slots()


def png_bytes(width: int = 64, height: int = 32, alpha: bool = False) -> bytes:
    mode = "RGBA" if alpha else "RGB"
    color = (20, 120, 180, 128) if alpha else (20, 120, 180)
    image = Image.new(mode, (width, height), color)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
