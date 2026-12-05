"""Repositories. No credential is ever serialized back to the browser unmasked."""

from __future__ import annotations

import json
import os
from typing import Any

from app.config import mask_secret
from app.core.events import utc_now
from app.core.ids import new_id
from app.core.secrets import decrypt_secret, encrypt_secret
from app.db.database import connection
from app.models.schemas import Capabilities, ProviderOut


def _json(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        loaded = json.loads(value)
        return default if loaded is None else loaded
    except json.JSONDecodeError:
        return default


def _provider_out(row: Any) -> ProviderOut:
    api_key_env = row["api_key_env"] if "api_key_env" in row.keys() else None
    secret = decrypt_secret(row["api_key"]) or (
        os.getenv(str(api_key_env)) if api_key_env else None
    )
    return ProviderOut(
        id=row["id"],
        name=row["name"],
        type=row["type"],
        base_url=row["base_url"],
        model_id=row["model_id"],
        api_key_masked=mask_secret(secret),
        api_key_env=api_key_env,
        timeout_seconds=row["timeout_seconds"],
        system_prompt=row["system_prompt"],
        preprocessing_profile=row["preprocessing_profile"],
        extra=_json(row["extra"], {}),
        capabilities=Capabilities(**_json(row["capabilities"], {})),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


async def list_providers() -> list[ProviderOut]:
    async with connection() as db:
        async with db.execute("SELECT * FROM providers ORDER BY created_at") as cur:
            rows = await cur.fetchall()
    return [_provider_out(r) for r in rows]


async def get_provider(provider_id: str) -> dict[str, Any] | None:
    async with connection() as db:
        async with db.execute("SELECT * FROM providers WHERE id=?", (provider_id,)) as cur:
            row = await cur.fetchone()
    if row is None:
        return None
    result = dict(row)
    result["api_key"] = decrypt_secret(row["api_key"])
    result["capabilities"] = _json(row["capabilities"], {})
    result["extra"] = _json(row["extra"], {})
    return result


async def create_provider(data: dict[str, Any]) -> ProviderOut:
    now = utc_now()
    provider_id = new_id("prov")
    async with connection() as db:
        await db.execute(
            """INSERT INTO providers
               (id,name,type,base_url,model_id,api_key,api_key_env,timeout_seconds,system_prompt,
                preprocessing_profile,capabilities,extra,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                provider_id,
                data["name"],
                data["type"],
                data.get("base_url"),
                data.get("model_id", ""),
                encrypt_secret(data.get("api_key")),
                data.get("api_key_env"),
                data.get("timeout_seconds"),
                data.get("system_prompt"),
                data.get("preprocessing_profile", "reference"),
                json.dumps(data.get("capabilities", {})),
                json.dumps(data.get("extra", {})),
                now,
                now,
            ),
        )
        await db.commit()
        async with db.execute("SELECT * FROM providers WHERE id=?", (provider_id,)) as cur:
            row = await cur.fetchone()
    return _provider_out(row)


async def update_provider(provider_id: str, changes: dict[str, Any]) -> ProviderOut | None:
    existing = await get_provider(provider_id)
    if existing is None:
        return None
    merged = {**existing, **changes}
    async with connection() as db:
        await db.execute(
            """UPDATE providers SET name=?,type=?,base_url=?,model_id=?,api_key=?,api_key_env=?,
               timeout_seconds=?,system_prompt=?,preprocessing_profile=?,capabilities=?,
               extra=?,updated_at=? WHERE id=?""",
            (
                merged["name"],
                merged["type"],
                merged.get("base_url"),
                merged.get("model_id", ""),
                encrypt_secret(merged.get("api_key")),
                merged.get("api_key_env"),
                merged.get("timeout_seconds"),
                merged.get("system_prompt"),
                merged.get("preprocessing_profile", "reference"),
                json.dumps(merged.get("capabilities", {})),
                json.dumps(merged.get("extra", {})),
                utc_now(),
                provider_id,
            ),
        )
        await db.commit()
        async with db.execute("SELECT * FROM providers WHERE id=?", (provider_id,)) as cur:
            row = await cur.fetchone()
    return _provider_out(row)


async def delete_provider(provider_id: str) -> bool:
    async with connection() as db:
        cur = await db.execute("DELETE FROM providers WHERE id=?", (provider_id,))
        await db.commit()
        return cur.rowcount > 0


async def create_project(title: str) -> dict[str, Any]:
    now = utc_now()
    project_id = new_id("prj")
    async with connection() as db:
        await db.execute(
            "INSERT INTO projects (id,title,created_at,updated_at) VALUES (?,?,?,?)",
            (project_id, title, now, now),
        )
        await db.commit()
        async with db.execute("SELECT * FROM projects WHERE id=?", (project_id,)) as cur:
            return dict(await cur.fetchone())


async def list_projects() -> list[dict[str, Any]]:
    async with connection() as db:
        async with db.execute("SELECT * FROM projects ORDER BY updated_at DESC") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_project(project_id: str) -> dict[str, Any] | None:
    async with connection() as db:
        async with db.execute("SELECT * FROM projects WHERE id=?", (project_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def update_project(project_id: str, title: str) -> dict[str, Any] | None:
    async with connection() as db:
        await db.execute(
            "UPDATE projects SET title=?,updated_at=? WHERE id=?",
            (title, utc_now(), project_id),
        )
        await db.commit()
        async with db.execute("SELECT * FROM projects WHERE id=?", (project_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def delete_project(project_id: str) -> bool:
    async with connection() as db:
        cur = await db.execute("DELETE FROM projects WHERE id=?", (project_id,))
        await db.commit()
        return cur.rowcount > 0


async def create_image(record: dict[str, Any]) -> dict[str, Any]:
    async with connection() as db:
        await db.execute(
            """INSERT INTO images (id,project_id,filename,path,mime,size,width,height,transform,created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                record["id"],
                record["project_id"],
                record["filename"],
                record["path"],
                record["mime"],
                record["size"],
                record["width"],
                record["height"],
                json.dumps(record.get("transform")),
                utc_now(),
            ),
        )
        await db.commit()
        async with db.execute("SELECT * FROM images WHERE id=?", (record["id"],)) as cur:
            return dict(await cur.fetchone())


async def get_image(image_id: str) -> dict[str, Any] | None:
    async with connection() as db:
        async with db.execute("SELECT * FROM images WHERE id=?", (image_id,)) as cur:
            row = await cur.fetchone()
    if row is None:
        return None
    result = dict(row)
    result["transform"] = _json(row["transform"], None)
    return result


async def set_image_transform(image_id: str, transform: dict[str, Any]) -> None:
    async with connection() as db:
        await db.execute(
            "UPDATE images SET transform=? WHERE id=?", (json.dumps(transform), image_id)
        )
        await db.commit()


async def list_images(project_id: str | None = None) -> list[dict[str, Any]]:
    async with connection() as db:
        if project_id:
            async with db.execute(
                "SELECT * FROM images WHERE project_id=? ORDER BY created_at DESC", (project_id,)
            ) as cur:
                rows = await cur.fetchall()
        else:
            async with db.execute("SELECT * FROM images ORDER BY created_at DESC") as cur:
                rows = await cur.fetchall()
    return [
        {**dict(r), "transform": _json(r["transform"], None)} for r in rows
    ]


async def create_generation(record: dict[str, Any]) -> dict[str, Any]:
    async with connection() as db:
        await db.execute(
            """INSERT INTO generations
               (id,project_id,image_id,provider_id,status,mode,settings,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                record["id"],
                record["project_id"],
                record["image_id"],
                record["provider_id"],
                record["status"],
                record["mode"],
                json.dumps(record.get("settings", {})),
                utc_now(),
                utc_now(),
            ),
        )
        await db.commit()
        async with db.execute("SELECT * FROM generations WHERE id=?", (record["id"],)) as cur:
            return dict(await cur.fetchone())


async def get_generation(generation_id: str) -> dict[str, Any] | None:
    async with connection() as db:
        async with db.execute(
            "SELECT * FROM generations WHERE id=?", (generation_id,)
        ) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def update_generation(generation_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {
        "status",
        "raw_output",
        "svg",
        "validation",
        "certificate",
        "take_count",
        "error",
        "settings",
    }
    assignments = []
    values: list[Any] = []
    for key, value in changes.items():
        if key not in allowed:
            continue
        assignments.append(f"{key}=?")
        values.append(
            json.dumps(value)
            if key in {"validation", "settings", "certificate"} and not isinstance(value, str)
            else value
        )
    if not assignments:
        return await get_generation(generation_id)
    assignments.append("updated_at=?")
    values.append(utc_now())
    values.append(generation_id)
    async with connection() as db:
        await db.execute(
            f"UPDATE generations SET {','.join(assignments)} WHERE id=?", values
        )
        await db.commit()
        async with db.execute("SELECT * FROM generations WHERE id=?", (generation_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def list_generations(project_id: str | None = None) -> list[dict[str, Any]]:
    async with connection() as db:
        if project_id:
            async with db.execute(
                "SELECT * FROM generations WHERE project_id=? ORDER BY created_at DESC",
                (project_id,),
            ) as cur:
                return [dict(r) for r in await cur.fetchall()]
        async with db.execute("SELECT * FROM generations ORDER BY created_at DESC") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def append_event(event: Any) -> None:
    async with connection() as db:
        await db.execute(
            "INSERT OR REPLACE INTO events (job_id,seq,type,ts,data) VALUES (?,?,?,?,?)",
            (
                event.job_id,
                event.seq,
                event.type,
                event.ts,
                json.dumps(event.data, ensure_ascii=False),
            ),
        )
        await db.commit()


async def get_events(job_id: str, after_seq: int = 0) -> list[dict[str, Any]]:
    async with connection() as db:
        async with db.execute(
            "SELECT * FROM events WHERE job_id=? AND seq>? ORDER BY seq", (job_id, after_seq)
        ) as cur:
            rows = await cur.fetchall()
    return [
        {
            "jobId": r["job_id"],
            "seq": r["seq"],
            "type": r["type"],
            "ts": r["ts"],
            "data": _json(r["data"], {}),
        }
        for r in rows
    ]


async def add_revision(generation_id: str, label: str, svg: str) -> dict[str, Any]:
    revision_id = new_id("rev")
    record = {
        "id": revision_id,
        "generation_id": generation_id,
        "label": label,
        "svg": svg,
        "created_at": utc_now(),
    }
    async with connection() as db:
        await db.execute(
            "INSERT INTO revisions (id,generation_id,label,svg,created_at) VALUES (?,?,?,?,?)",
            (revision_id, generation_id, label, svg, record["created_at"]),
        )
        await db.commit()
    return record


async def list_revisions(generation_id: str) -> list[dict[str, Any]]:
    async with connection() as db:
        async with db.execute(
            "SELECT * FROM revisions WHERE generation_id=? ORDER BY created_at",
            (generation_id,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_revision(generation_id: str, revision_id: str) -> dict[str, Any] | None:
    async with connection() as db:
        async with db.execute(
            "SELECT * FROM revisions WHERE generation_id=? AND id=?",
            (generation_id, revision_id),
        ) as cur:
            row = await cur.fetchone()
    return dict(row) if row is not None else None


async def add_checkpoint(
    generation_id: str, seq: int, raw_offset: int, svg: str
) -> dict[str, Any]:
    checkpoint_id = new_id("chk")
    record = {
        "id": checkpoint_id,
        "generation_id": generation_id,
        "seq": seq,
        "raw_offset": raw_offset,
        "svg": svg,
        "created_at": utc_now(),
    }
    async with connection() as db:
        await db.execute(
            """INSERT INTO checkpoints (id,generation_id,seq,raw_offset,svg,created_at)
               VALUES (?,?,?,?,?,?)""",
            (
                checkpoint_id,
                generation_id,
                seq,
                raw_offset,
                svg,
                record["created_at"],
            ),
        )
        await db.commit()
    return record


async def list_checkpoints(generation_id: str) -> list[dict[str, Any]]:
    async with connection() as db:
        async with db.execute(
            "SELECT * FROM checkpoints WHERE generation_id=? ORDER BY seq", (generation_id,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


# ---------------------------------------------------------------------------
# Scoped automation keys
# ---------------------------------------------------------------------------


def hash_api_key(token: str) -> str:
    import hashlib

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_api_key(name: str, scopes: list[str]) -> dict[str, Any]:
    import secrets

    token = "avk_" + secrets.token_urlsafe(32)
    record = {
        "id": new_id("key"),
        "name": name,
        "key_hash": hash_api_key(token),
        "scopes": sorted(set(scopes)),
        "created_at": utc_now(),
        "last_used_at": None,
        "revoked_at": None,
    }
    async with connection() as db:
        await db.execute(
            """INSERT INTO api_keys (id,name,key_hash,scopes,created_at,last_used_at,revoked_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                record["id"],
                record["name"],
                record["key_hash"],
                json.dumps(record["scopes"]),
                record["created_at"],
                None,
                None,
            ),
        )
        await db.commit()
    # The plaintext token is returned exactly once, at creation time.
    return {**record, "token": token}


async def get_api_key_by_token(token: str) -> dict[str, Any] | None:
    async with connection() as db:
        async with db.execute(
            "SELECT * FROM api_keys WHERE key_hash=? AND revoked_at IS NULL",
            (hash_api_key(token),),
        ) as cur:
            row = await cur.fetchone()
    if row is None:
        return None
    result = dict(row)
    result["scopes"] = _json(row["scopes"], [])
    return result


async def touch_api_key(key_id: str) -> None:
    async with connection() as db:
        await db.execute(
            "UPDATE api_keys SET last_used_at=? WHERE id=?", (utc_now(), key_id)
        )
        await db.commit()


async def list_api_keys() -> list[dict[str, Any]]:
    async with connection() as db:
        async with db.execute("SELECT * FROM api_keys ORDER BY created_at") as cur:
            rows = await cur.fetchall()
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "scopes": _json(row["scopes"], []),
            "created_at": row["created_at"],
            "last_used_at": row["last_used_at"],
            "revoked": row["revoked_at"] is not None,
        }
        for row in rows
    ]


async def revoke_api_key(key_id: str) -> bool:
    async with connection() as db:
        cur = await db.execute(
            "UPDATE api_keys SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
            (utc_now(), key_id),
        )
        await db.commit()
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Batches
# ---------------------------------------------------------------------------


async def create_batch(
    project_id: str,
    provider_id: str,
    settings_payload: dict[str, Any],
    output_formats: list[str],
    image_ids: list[str],
    jobs: int = 2,
) -> dict[str, Any]:
    batch_id = new_id("bat")
    now = utc_now()
    items = [
        {
            "id": new_id("bit"),
            "batch_id": batch_id,
            "image_id": image_id,
            "generation_id": None,
            "status": "queued",
            "error": None,
            "created_at": now,
            "updated_at": now,
        }
        for image_id in image_ids
    ]
    async with connection() as db:
        await db.execute(
            """INSERT INTO batches (id,project_id,provider_id,settings,output_formats,jobs,status,error,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                batch_id,
                project_id,
                provider_id,
                json.dumps(settings_payload, sort_keys=True),
                json.dumps(output_formats),
                jobs,
                "queued",
                None,
                now,
                now,
            ),
        )
        await db.executemany(
            """INSERT INTO batch_items (id,batch_id,image_id,generation_id,status,error,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            [
                (
                    item["id"],
                    item["batch_id"],
                    item["image_id"],
                    None,
                    "queued",
                    None,
                    item["created_at"],
                    item["updated_at"],
                )
                for item in items
            ],
        )
        await db.commit()
    return {
        "id": batch_id,
        "project_id": project_id,
        "provider_id": provider_id,
        "settings": settings_payload,
        "output_formats": output_formats,
        "jobs": jobs,
        "status": "queued",
        "error": None,
        "created_at": now,
        "updated_at": now,
        "items": items,
    }


async def get_batch(batch_id: str) -> dict[str, Any] | None:
    async with connection() as db:
        async with db.execute("SELECT * FROM batches WHERE id=?", (batch_id,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        async with db.execute(
            "SELECT * FROM batch_items WHERE batch_id=? ORDER BY created_at", (batch_id,)
        ) as cur:
            item_rows = await cur.fetchall()
    return {
        **dict(row),
        "settings": _json(row["settings"], {}),
        "output_formats": _json(row["output_formats"], ["svg"]),
        "items": [dict(item) for item in item_rows],
    }


async def update_batch(batch_id: str, changes: dict[str, Any]) -> None:
    if not changes:
        return
    allowed = {"status", "error", "updated_at"}
    values = {key: value for key, value in changes.items() if key in allowed}
    values.setdefault("updated_at", utc_now())
    assignments = ", ".join(f"{key}=?" for key in values)
    async with connection() as db:
        await db.execute(
            f"UPDATE batches SET {assignments} WHERE id=?",
            (*values.values(), batch_id),
        )
        await db.commit()


async def update_batch_item(item_id: str, changes: dict[str, Any]) -> None:
    if not changes:
        return
    allowed = {"generation_id", "status", "error", "updated_at"}
    values = {key: value for key, value in changes.items() if key in allowed}
    values.setdefault("updated_at", utc_now())
    assignments = ", ".join(f"{key}=?" for key in values)
    async with connection() as db:
        await db.execute(
            f"UPDATE batch_items SET {assignments} WHERE id=?",
            (*values.values(), item_id),
        )
        await db.commit()
