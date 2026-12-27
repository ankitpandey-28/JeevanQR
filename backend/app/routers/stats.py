from fastapi import APIRouter

from app import storage
from app.config import settings
from app.db.engine import database_mark

router = APIRouter(tags=["Statistics"])

@router.get('/api/health', summary="Health check", description="For monitoring. Answers 503 if the database cannot be used.")
async def health():
    answer = {'status': 'ok', 'storage': await storage.check()}
    if settings.is_preview and settings.uses_postgres:
        answer['database'] = database_mark()  # So that check_preview.py can prove that it is the test database
    return answer


@router.get('/api/stats', summary="Get statistics", description="Get database statistics including total users, accident logs, photos, and last update timestamp.")
async def stats():
    return await storage.get_stats()
