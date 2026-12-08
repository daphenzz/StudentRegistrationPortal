from fastapi import FastAPI, Request
from app.database import Base, engine, ensure_class_year_column
from app.registration import router as registration_router

# Veritabanında students tablosu yoksa otomatik oluşturur
Base.metadata.create_all(bind=engine)
ensure_class_year_column()

app = FastAPI(
    title="Öğrenci Kayıt Sistemi API",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'"
    )
    return response


app.include_router(registration_router)


@app.get("/")
def root():
    return {"message": "Öğrenci Kayıt Sistemi çalışıyor."}