import os
import re
import sqlite3
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("autofipe")
FIPE_API = "https://fipe.parallelum.com.br/api/v2"
DB_PATH = os.getenv("DB_PATH", "/var/data/autofipe.db")
scheduler = AsyncIOScheduler(timezone="America/Sao_Paulo")


def connect():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS vehicles (
          code_fipe TEXT NOT NULL,
          brand_id TEXT NOT NULL,
          model_id TEXT NOT NULL,
          year_id TEXT NOT NULL,
          brand TEXT NOT NULL,
          model TEXT NOT NULL,
          model_year TEXT,
          fuel TEXT,
          updated_at TEXT NOT NULL,
          PRIMARY KEY(code_fipe, year_id)
        );
        CREATE TABLE IF NOT EXISTS price_snapshots (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          code_fipe TEXT NOT NULL,
          year_id TEXT NOT NULL,
          reference_code TEXT NOT NULL,
          reference_month TEXT,
          price_brl REAL NOT NULL,
          source TEXT NOT NULL DEFAULT 'parallelum',
          captured_at TEXT NOT NULL,
          UNIQUE(code_fipe, year_id, reference_code)
        );
        CREATE INDEX IF NOT EXISTS idx_history ON price_snapshots(code_fipe, year_id, reference_code);

        CREATE TABLE IF NOT EXISTS vehicle_photos (
          photo_key TEXT PRIMARY KEY,
          brand TEXT NOT NULL,
          model TEXT NOT NULL,
          model_year TEXT,
          image_url TEXT,
          file_page TEXT,
          file_title TEXT,
          artist TEXT,
          license TEXT,
          found INTEGER NOT NULL DEFAULT 0,
          fetched_at TEXT NOT NULL
        );
        """)


def parse_price(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[^\d,.-]", "", str(value or ""))
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        raise ValueError("Preço inválido recebido da API FIPE")


class SnapshotIn(BaseModel):
    codeFipe: str = Field(min_length=1, max_length=40)
    brandId: str = Field(min_length=1, max_length=30)
    modelId: str = Field(min_length=1, max_length=30)
    yearId: str = Field(min_length=1, max_length=30)
    brand: str = Field(min_length=1, max_length=120)
    model: str = Field(min_length=1, max_length=180)
    modelYear: Optional[str] = None
    fuel: Optional[str] = None
    price: str = Field(min_length=1, max_length=40)
    referenceMonth: Optional[str] = None


def save_snapshot(data: dict, reference_code: str, reference_month: str, price: float):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute("""
          INSERT INTO vehicles(code_fipe,brand_id,model_id,year_id,brand,model,model_year,fuel,updated_at)
          VALUES(?,?,?,?,?,?,?,?,?)
          ON CONFLICT(code_fipe,year_id) DO UPDATE SET
            brand_id=excluded.brand_id, model_id=excluded.model_id, brand=excluded.brand,
            model=excluded.model, model_year=excluded.model_year, fuel=excluded.fuel,
            updated_at=excluded.updated_at
        """, (data["codeFipe"], data["brandId"], data["modelId"], data["yearId"],
              data["brand"], data["model"], data.get("modelYear"), data.get("fuel"), now))
        db.execute("""
          INSERT INTO price_snapshots(code_fipe,year_id,reference_code,reference_month,price_brl,source,captured_at)
          VALUES(?,?,?,?,?,'parallelum',?)
          ON CONFLICT(code_fipe,year_id,reference_code) DO UPDATE SET
            price_brl=excluded.price_brl, reference_month=excluded.reference_month, captured_at=excluded.captured_at
        """, (data["codeFipe"], data["yearId"], str(reference_code), reference_month, price, now))


async def collect_monthly():
    log.info("Starting monthly FIPE collection")
    try:
        async with httpx.AsyncClient(timeout=35) as client:
            response = await client.get(f"{FIPE_API}/references")
            response.raise_for_status()
            refs = response.json()
            if not refs:
                return
            latest = refs[0]
            ref_code = str(latest.get("code", ""))
            ref_month = str(latest.get("month", latest.get("name", ref_code)))
            with connect() as db:
                vehicles = [dict(row) for row in db.execute("SELECT * FROM vehicles").fetchall()]
            for vehicle in vehicles:
                try:
                    url = (f'{FIPE_API}/cars/brands/{vehicle["brand_id"]}/models/'
                           f'{vehicle["model_id"]}/years/{vehicle["year_id"]}')
                    result = await client.get(url, params={"reference": ref_code})
                    result.raise_for_status()
                    detail = result.json()
                    price = parse_price(detail.get("price"))
                    save_snapshot({
                        "codeFipe": vehicle["code_fipe"], "brandId": vehicle["brand_id"],
                        "modelId": vehicle["model_id"], "yearId": vehicle["year_id"],
                        "brand": detail.get("brand") or vehicle["brand"],
                        "model": detail.get("model") or vehicle["model"],
                        "modelYear": str(detail.get("modelYear") or vehicle["model_year"] or ""),
                        "fuel": detail.get("fuel") or vehicle["fuel"] or ""
                    }, str(detail.get("referenceMonth") or ref_month), str(detail.get("referenceMonth") or ref_month), price)
                    log.info("Saved %s at reference %s", vehicle["code_fipe"], ref_code)
                except Exception:
                    log.exception("Could not collect %s", vehicle["code_fipe"])
    except Exception:
        log.exception("Monthly FIPE collection failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler.add_job(collect_monthly, CronTrigger(day=1, hour=5, minute=15), id="monthly-fipe", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="AutoFipe History API", version="1.0.0", lifespan=lifespan)
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"])


@app.get("/health")
def health():
    with connect() as db:
        count = db.execute("SELECT COUNT(*) FROM vehicles").fetchone()[0]
        snapshots = db.execute("SELECT COUNT(*) FROM price_snapshots").fetchone()[0]
    return {"status": "ok", "tracked_vehicles": count, "snapshots": snapshots}


@app.post("/api/snapshots")
def create_snapshot(data: SnapshotIn):
    try:
        price = parse_price(data.price)
        if price <= 0:
            raise ValueError("Preço deve ser maior que zero")
        reference = data.referenceMonth or datetime.now().strftime("%Y-%m")
        ref_code = re.sub(r"[^A-Za-z0-9_-]", "-", reference)
        save_snapshot(data.model_dump(), ref_code, reference, price)
        return {"saved": True, "reference": reference, "price": price}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.get("/api/history/{code_fipe}")
def get_history(code_fipe: str, year_id: str):
    with connect() as db:
        rows = db.execute("""
          SELECT reference_code, reference_month, price_brl, captured_at
          FROM price_snapshots WHERE code_fipe=? AND year_id=?
          ORDER BY captured_at ASC, id ASC
        """, (code_fipe, year_id)).fetchall()
    return {"codeFipe": code_fipe, "history": [
        {"reference": r["reference_code"], "month": r["reference_month"],
         "price": r["price_brl"], "capturedAt": r["captured_at"]} for r in rows
    ]}


def _photo_text(value):
    if isinstance(value, dict):
        return str(value.get("value") or "")
    return str(value or "")


def _photo_key(brand: str, model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", f"{brand} {model}".lower()).strip("-")


async def _search_commons_photo(brand: str, model: str, model_year: Optional[str] = None):
    # Commons search is inconsistent with exact quoted phrases. Try broad variants,
    # then rank the returned file titles locally to avoid requiring every word.
    brand_clean = re.sub(r"\s+", " ", brand).strip()
    model_clean = re.sub(r"\s+", " ", model).strip()
    queries = [
        f'"{brand_clean} {model_clean}"',
        f'{brand_clean} {model_clean}',
        f'{model_clean} {brand_clean}',
        f'{model_clean} car',
        model_clean,
    ]
    if model_year:
        queries.insert(1, f'{brand_clean} {model_clean} {model_year}')
    queries = list(dict.fromkeys(q for q in queries if q))
    headers = {"User-Agent": "AutoFipe/1.1 (vehicle photo lookup; contact: project repository)"}

    # Model terms carry more weight than brand terms. Short model names such as
    # "Gol" are retained, while generic words are ignored.
    model_tokens = [t for t in re.findall(r"[a-z0-9]+", model_clean.lower()) if len(t) >= 2]
    brand_tokens = [t for t in re.findall(r"[a-z0-9]+", brand_clean.lower()) if len(t) >= 3]
    excluded = ("logo", "emblem", "badge", "brochure", "manual", "sign", "dealership")
    async with httpx.AsyncClient(timeout=22, follow_redirects=True, headers=headers) as client:
        seen = {}
        for query in queries:
            try:
                response = await client.get(
                    "https://commons.wikimedia.org/w/api.php",
                    params={
                        "action": "query", "generator": "search",
                        "gsrsearch": query, "gsrnamespace": 6, "gsrlimit": 30,
                        "prop": "imageinfo", "iiprop": "url|extmetadata",
                        "iiurlwidth": 1000, "format": "json"
                    }
                )
                response.raise_for_status()
                pages = response.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    info = (page.get("imageinfo") or [{}])[0]
                    thumb = info.get("thumburl") or info.get("url")
                    if not thumb:
                        continue
                    title = page.get("title", "")
                    normalized = re.sub(r"[^a-z0-9]+", " ", title.lower())
                    model_hits = sum(1 for token in model_tokens if token in normalized.split())
                    brand_hits = sum(1 for token in brand_tokens if token in normalized.split())
                    # Require at least one model token; brand/model query ranking
                    # alone is not enough to accept an unrelated image.
                    if model_hits == 0:
                        continue
                    score = model_hits * 5 + brand_hits * 2
                    if any(word in normalized for word in excluded):
                        score -= 10
                    if any(word in normalized for word in ("interior", "engine", "dashboard", "wheel", "logo")):
                        score -= 4
                    meta = info.get("extmetadata") or {}
                    candidate = {
                        "image_url": thumb,
                        "file_page": info.get("descriptionurl") or "",
                        "file_title": title,
                        "artist": _photo_text(meta.get("Artist")),
                        "license": _photo_text(meta.get("LicenseShortName")),
                    }
                    previous = seen.get(title)
                    if previous is None or score > previous[0]:
                        seen[title] = (score, candidate)
            except Exception:
                log.exception("Wikimedia Commons photo search failed for query %r", query)

    if not seen:
        return None
    ranked = sorted(seen.values(), key=lambda item: item[0], reverse=True)
    best_score, best = ranked[0]
    return best if best_score >= 5 else None

@app.get("/api/photo")
async def get_vehicle_photo(brand: str, model: str, model_year: Optional[str] = None):
    brand = brand.strip()[:120]
    model = model.strip()[:180]
    if not brand or not model:
        raise HTTPException(status_code=422, detail="Informe marca e modelo.")
    key = _photo_key(brand, model)
    now = datetime.now(timezone.utc)
    with connect() as db:
        cached = db.execute("SELECT * FROM vehicle_photos WHERE photo_key=?", (key,)).fetchone()
    if cached:
        try:
            age = (now - datetime.fromisoformat(cached["fetched_at"])).total_seconds()
        except ValueError:
            age = 10**12
        ttl = 30 * 86400 if cached["found"] else 6 * 3600
        if age < ttl:
            return {
                "found": bool(cached["found"]), "imageUrl": cached["image_url"],
                "filePage": cached["file_page"], "fileTitle": cached["file_title"],
                "artist": cached["artist"], "license": cached["license"], "cached": True
            }
    photo = await _search_commons_photo(brand, model, model_year)
    fetched_at = now.isoformat()
    with connect() as db:
        db.execute("""
          INSERT INTO vehicle_photos(photo_key,brand,model,model_year,image_url,file_page,file_title,artist,license,found,fetched_at)
          VALUES(?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(photo_key) DO UPDATE SET
            brand=excluded.brand, model=excluded.model, model_year=excluded.model_year,
            image_url=excluded.image_url, file_page=excluded.file_page, file_title=excluded.file_title,
            artist=excluded.artist, license=excluded.license, found=excluded.found, fetched_at=excluded.fetched_at
        """, (key, brand, model, model_year or "", photo.get("image_url") if photo else None,
              photo.get("file_page") if photo else None, photo.get("file_title") if photo else None,
              photo.get("artist") if photo else None, photo.get("license") if photo else None,
              1 if photo else 0, fetched_at))
    return {"found": bool(photo), "cached": False, **({
        "imageUrl": photo["image_url"], "filePage": photo["file_page"],
        "fileTitle": photo["file_title"], "artist": photo["artist"], "license": photo["license"]
    } if photo else {})}


@app.get("/api/vehicles")
def tracked_vehicles():
    with connect() as db:
        rows = db.execute("SELECT code_fipe,brand,model,model_year,fuel,updated_at FROM vehicles ORDER BY brand,model").fetchall()
    return [dict(row) for row in rows]
