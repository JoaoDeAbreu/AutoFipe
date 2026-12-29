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
            latest = refs[-1]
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


@app.get("/api/vehicles")
def tracked_vehicles():
    with connect() as db:
        rows = db.execute("SELECT code_fipe,brand,model,model_year,fuel,updated_at FROM vehicles ORDER BY brand,model").fetchall()
    return [dict(row) for row in rows]
