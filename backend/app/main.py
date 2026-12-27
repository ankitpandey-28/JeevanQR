import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import storage
from app.config import settings
from app.db.engine import StorageUnavailable
from app.middleware.error_handler import (
    generic_exception_handler,
    http_exception_handler,
    storage_exception_handler,
)
from app.middleware.security import add_security
from app.routers import pages, photos, qr, registration, stats, users
from app.services.site_url import SiteUrlError, get_site_url

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan handler (replaces deprecated on_event)."""
    logger.info('=========================================')
    logger.info('  QR Emergency Alert System (FastAPI)')
    logger.info('=========================================')
    logger.info(f'  Environment: {settings.ENVIRONMENT}')
    logger.info(f'  Serverless: {settings.is_serverless}')
    logger.info(f"  Storage: {'PostgreSQL' if settings.uses_postgres else 'JSON files'}")
    logger.info('=========================================')
    if settings.is_serverless and not settings.uses_postgres:
        logger.warning('DATABASE_URL is not set: nothing is stored, and QR codes cannot be switched off')
    if settings.is_public_site:
        try:
            get_site_url('')
        except SiteUrlError as error:
            logger.error('QR codes cannot be created: %s', error)
    # In the background: the page with the 112 button must not wait for the database
    warming = asyncio.create_task(storage.warm_up()) if settings.uses_postgres else None
    yield
    if warming:
        warming.cancel()


app = FastAPI(
    title='QR Emergency Alert System',
    description='Backend API for JeevanQR emergency QR code system',
    version='1.0.0',
    lifespan=lifespan,
)

add_security(app)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.ALLOWED_ORIGIN] if settings.ALLOWED_ORIGIN else ['*'],
    allow_credentials=False,  # There are no cookies or logins
    allow_methods=['*'],
    allow_headers=['*'],
)

# Exception handlers
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(StorageUnavailable, storage_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

# Include routers - ORDER MATTERS!
# API routes must come BEFORE static file mounts
app.include_router(registration.router)
app.include_router(qr.router)
app.include_router(users.router)
app.include_router(photos.router)
app.include_router(stats.router)
app.include_router(pages.router)

# Static file mounts - AFTER routers
# Mount /css, /js from frontend directory
app.mount('/css', StaticFiles(directory=str(settings.FRONTEND_DIR / 'css')), name='css')
app.mount('/js', StaticFiles(directory=str(settings.FRONTEND_DIR / 'js')), name='js')

# Mount uploads directory
if settings.UPLOADS_DIR.exists() or not settings.is_serverless:
    settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    app.mount('/uploads', StaticFiles(directory=str(settings.UPLOADS_DIR)), name='uploads')

# Serve favicon and other static files from frontend root
# This must be LAST (catch-all)
app.mount('/', StaticFiles(directory=str(settings.FRONTEND_DIR), html=False), name='frontend_static')
