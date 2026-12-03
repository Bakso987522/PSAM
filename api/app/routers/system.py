import psycopg
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.config import settings
from app.db import get_db

router = APIRouter(tags=["system"])


@router.get("/health")
def health():
    """Stan API i bazy. Gdy baza jest niedostępna, zwraca 503 zamiast błędu 500."""
    try:
        with psycopg.connect(settings.database_url, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
    except psycopg.Error:
        return JSONResponse(status_code=503, content={"status": "error", "db": False})
    return {"status": "ok", "db": True}


@router.get("/data-version")
def data_version(db=Depends(get_db)):
    """Data publikacji wersji danych, z której korzysta system (WF-14)."""
    row = db.execute(
        """
        SELECT published_at
        FROM import_history
        WHERE published_at IS NOT NULL AND status = 'success'
        ORDER BY imported_at DESC
        LIMIT 1
        """
    ).fetchone()
    return {"publishedAt": row["published_at"] if row else None}