import logging
import time
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.dependencies import DatabaseSession, QdrantClientDep, RedisClient
from backend.db.neo4j_client import get_neo4j_driver
from backend.registry import model_registry

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["System Health"])

APP_START_TIME = time.time()

@router.get("/live")
async def liveness_probe():
    """Simple HTTP ping to verify the server process is running."""
    return {"status": "ok", "uptime": round(time.time() - APP_START_TIME, 2)}

@router.get("/ready")
async def readiness_probe(
    db: DatabaseSession,
    qdrant: QdrantClientDep,
    redis: RedisClient
):
    """Deep readiness check validating all critical infrastructure connections."""
    health_status = {
        "status": "ok",
        "components": {}
    }
    
    is_ready = True
    
    # Check Postgres
    try:
        await db.execute(text("SELECT 1"))
        health_status["components"]["postgres"] = "ok"
    except Exception as e:
        logger.error(f"Postgres health check failed: {e}")
        health_status["components"]["postgres"] = "failed"
        is_ready = False
        
    # Check Neo4j
    try:
        neo4j = await get_neo4j_driver()
        async with neo4j.session() as session:
            await session.run("RETURN 1")
        health_status["components"]["neo4j"] = "ok"
    except Exception as e:
        logger.error(f"Neo4j health check failed: {e}")
        health_status["components"]["neo4j"] = "failed"
        is_ready = False
        
    # Check Redis
    try:
        await redis.ping()
        health_status["components"]["redis"] = "ok"
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        # Redis only caches and carries live updates; the API works without it
        health_status["components"]["redis"] = "failed"
        
    # Check Qdrant
    try:
        # Just check collections list as a ping
        await qdrant.get_collections()
        health_status["components"]["qdrant"] = "ok"
    except Exception as e:
        logger.error(f"Qdrant health check failed: {e}")
        health_status["components"]["qdrant"] = "failed"
        is_ready = False
        
    # Check the AI provider (external, a failure doesn't make the app unready).
    # This confirms the key works, not that the account has quota left.
    import httpx
    from backend.config import settings
    from backend.core.llm import GEMINI_BASE_URL
    if settings.gemini_api_key:
        provider = "gemini"
        url = f"{GEMINI_BASE_URL}/models/{settings.gemini_model_name}"
        headers = {"x-goog-api-key": settings.gemini_api_key}
    else:
        provider = "huggingface"
        url = "https://huggingface.co/api/whoami-v2"
        headers = {"Authorization": f"Bearer {settings.hf_api_token}"}
    if not (settings.gemini_api_key or settings.hf_api_token):
        health_status["components"][provider] = "missing_token"
    else:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(url, headers=headers)
            health_status["components"][provider] = (
                "ok" if response.status_code == 200 else f"failed_status_{response.status_code}"
            )
        except Exception as e:
            logger.error(f"AI provider health check failed: {e}")
            health_status["components"][provider] = "failed_network"

    # Check Model Registry
    try:
        health_status["components"]["models"] = "ok" if model_registry.loaded else "not_loaded"
    except Exception:
        health_status["components"]["models"] = "failed"

    if not is_ready:
        health_status["status"] = "degraded"
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=health_status)
        
    return health_status
