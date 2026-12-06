"""
Database connection and operations module.

Provides MongoDB connection management and CRUD operations
for users, projects, and analysis runs.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING
from bson import ObjectId

from backend.config import settings

logger = logging.getLogger(__name__)

# Global database client
_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


async def connect_db() -> AsyncIOMotorDatabase:
    """Connect to MongoDB and return the database instance."""
    global _client, _db
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongodb_url, tz_aware=True)
        _db = _client[settings.mongodb_db_name]
        await _create_indexes(_db)
        masked_url = re.sub(r"://([^:]+):([^@]+)@", r"://\1:***@", settings.mongodb_url)
        logger.info("Connected to MongoDB: %s/%s", masked_url, settings.mongodb_db_name)
    return _db


async def close_db() -> None:
    """Close the MongoDB connection."""
    global _client, _db
    if _client:
        _client.close()
        _client = None
        _db = None
        logger.info("MongoDB connection closed")


async def get_db() -> AsyncIOMotorDatabase:
    """Get the database instance, connecting if necessary."""
    if _db is None:
        return await connect_db()
    return _db


async def _create_indexes(db: AsyncIOMotorDatabase) -> None:
    """Create required database indexes."""
    try:
        # Users collection
        await db.users.create_index("email", unique=True)

        # Projects collection
        await db.projects.create_index("user_id")
        await db.projects.create_index([("user_id", ASCENDING), ("project_name", ASCENDING)])

        # Analysis runs collection
        await db.analysis_runs.create_index("user_id")
        await db.analysis_runs.create_index("project_id")
        await db.analysis_runs.create_index([("user_id", ASCENDING), ("started_at", DESCENDING)])
        await db.analysis_runs.create_index("status")

        logger.info("Database indexes created")
    except Exception as e:
        logger.error("Failed to create indexes: %s", e)


# ─── User Operations ────────────────────────────────────────────────────────

async def create_user(user_doc: dict) -> str:
    """Insert a user document and return its ID."""
    db = await get_db()
    result = await db.users.insert_one(user_doc)
    return str(result.inserted_id)


async def find_user_by_email(email: str) -> dict | None:
    """Find a user by email address."""
    db = await get_db()
    user = await db.users.find_one({"email": email.lower().strip()})
    if user:
        user["_id"] = str(user["_id"])
    return user


async def find_user_by_id(user_id: str) -> dict | None:
    """Find a user by ID."""
    db = await get_db()
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        if user:
            user["_id"] = str(user["_id"])
        return user
    except Exception:
        return None


# ─── Project Operations ─────────────────────────────────────────────────────

async def create_project(project_doc: dict) -> str:
    """Insert a project document and return its ID."""
    db = await get_db()
    result = await db.projects.insert_one(project_doc)
    return str(result.inserted_id)


async def find_projects_by_user(user_id: str) -> list[dict]:
    """Find all projects belonging to a user."""
    db = await get_db()
    cursor = db.projects.find({"user_id": user_id}).sort("created_at", DESCENDING)
    projects = []
    async for project in cursor:
        project["_id"] = str(project["_id"])
        projects.append(project)
    return projects


async def find_project_by_id(project_id: str, user_id: str | None = None) -> dict | None:
    """Find a project by ID, optionally filtering by user."""
    db = await get_db()
    try:
        query: dict[str, Any] = {"_id": ObjectId(project_id)}
        if user_id:
            query["user_id"] = user_id
        project = await db.projects.find_one(query)
        if project:
            project["_id"] = str(project["_id"])
        return project
    except Exception:
        return None


# ─── Analysis Run Operations ────────────────────────────────────────────────

async def create_analysis_run(run_doc: dict) -> str:
    """Insert an analysis run document and return its ID."""
    db = await get_db()
    result = await db.analysis_runs.insert_one(run_doc)
    return str(result.inserted_id)


async def update_analysis_run(run_id: str, update_data: dict) -> bool:
    """Update an analysis run document."""
    db = await get_db()
    try:
        result = await db.analysis_runs.update_one(
            {"_id": ObjectId(run_id)},
            {"$set": update_data},
        )
        return result.modified_count > 0
    except Exception as e:
        logger.error("Failed to update analysis run %s: %s", run_id, e)
        return False


SUMMARY_PROJECTION: dict[str, int] = {
    "static_analysis": 0,
    "defect_prediction": 0,
    "cicd_prediction": 0,
    "explainability": 0,
    "errors": 0,
}


async def find_analysis_run(
    run_id: str,
    user_id: str | None = None,
    summary_only: bool = False,
) -> dict | None:
    """Find an analysis run by ID, optionally filtering by user or excluding heavy blobs."""
    db = await get_db()
    try:
        query: dict[str, Any] = {"_id": ObjectId(run_id)}
        if user_id:
            query["user_id"] = user_id
        projection = SUMMARY_PROJECTION if summary_only else None
        run = await db.analysis_runs.find_one(query, projection)
        if run:
            run["_id"] = str(run["_id"])
        return run
    except Exception:
        return None


async def find_analysis_runs_by_user(
    user_id: str,
    skip: int = 0,
    limit: int = 20,
    project_id: str | None = None,
) -> list[dict]:
    """Find analysis runs for a user with pagination (excludes heavy report blobs)."""
    db = await get_db()
    query: dict[str, Any] = {"user_id": user_id}
    if project_id:
        query["project_id"] = project_id

    cursor = (
        db.analysis_runs.find(query, SUMMARY_PROJECTION)
        .sort("started_at", DESCENDING)
        .skip(skip)
        .limit(limit)
    )

    runs = []
    async for run in cursor:
        run["_id"] = str(run["_id"])
        runs.append(run)
    return runs


async def count_analysis_runs(user_id: str, project_id: str | None = None) -> int:
    """Count analysis runs for a user."""
    db = await get_db()
    query: dict[str, Any] = {"user_id": user_id}
    if project_id:
        query["project_id"] = project_id
    return await db.analysis_runs.count_documents(query)
