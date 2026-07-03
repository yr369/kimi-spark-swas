"""
asyncpg pool management — single shared pool, created at startup.
"""

import os
import asyncpg

DB_POOL: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    if DB_POOL is None:
        raise RuntimeError("DB pool not initialised — did the lifespan run?")
    return DB_POOL


async def init_pool():
    global DB_POOL
    DB_POOL = await asyncpg.create_pool(
        os.environ["DATABASE_URL"],
        min_size=2,
        max_size=10,
        command_timeout=60,
    )


async def close_pool():
    global DB_POOL
    if DB_POOL:
        await DB_POOL.close()
        DB_POOL = None
