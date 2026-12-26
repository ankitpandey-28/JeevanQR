from fastapi import APIRouter

from app import storage

router = APIRouter(tags=["Statistics"])

@router.get('/api/health', summary="Health check", description="For monitoring. Answers 503 if the database cannot be used.")
async def health():
    return {'status': 'ok', 'storage': await storage.check()}


@router.get('/api/stats', summary="Get statistics", description="Get database statistics including total users, accident logs, photos, and last update timestamp.")
async def stats():
    return await storage.get_stats()
