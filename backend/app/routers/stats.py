from fastapi import APIRouter

from app import storage

router = APIRouter(tags=["Statistics"])

@router.get('/api/stats', summary="Get statistics", description="Get database statistics including total users, accident logs, photos, and last update timestamp.")
async def stats():
    return await storage.get_stats()
