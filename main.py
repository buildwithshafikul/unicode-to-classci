# -*- coding: utf-8 -*-
"""
FastAPI backend  –  Unicode Bangla  ->  Bijoy Classic (SutonnyMJ)  ->  Word (.docx)

Routes
  GET  /             ->  index.html (UI)
  POST /api/convert  ->  { "output": "<Bijoy text>", "missing": [...] }
  POST /api/docx     ->  .docx file download

কনভার্টারের আসল কাজ txt_to_bijoy_docx.py ফাইলে (সেটা অপরিবর্তিত)।
Vercel এ entrypoint: main.py  (ভেতরে `app` নামের FastAPI অবজেক্ট)।
"""
import io
import re
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

import txt_to_bijoy_docx as conv

from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent
MAX_CHARS = 300_000          # Vercel এর রিকোয়েস্ট সাইজ সীমার ভেতরে থাকার জন্য
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

app = FastAPI(title="Unicode → Bijoy Classic")
_lock = threading.Lock()     # conv.fallback_log একটাই গ্লোবাল, তাই একসাথে একটাই কনভার্সন


class TextIn(BaseModel):
    text: str
    filename: str | None = None


# --------------------------------------------------------------------------- helpers
def _check(text: str) -> str:
    if not text or not text.strip():
        raise HTTPException(status_code=400, detail="টেক্সট খালি।")
    if len(text) > MAX_CHARS:
        raise HTTPException(status_code=413, detail=f"টেক্সট অনেক বড় (সর্বোচ্চ {MAX_CHARS:,} অক্ষর)।")
    return text


def _convert(text: str):
    """Returns (lines, missing) where lines = list of run-items per line."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u0644\u0627", "\u09b2\u09be")      # স্ট্রে আরবি لا -> লা
    with _lock:
        conv.fallback_log.clear()
        lines = [conv.line_to_items(line) for line in text.split("\n")]
        missing = [{"unicode": k, "bijoy": v} for k, v in conv.fallback_log.items()]
    return lines, missing


def _plain(items) -> str:
    """একটা লাইনের রান-আইটেম থেকে সাধারণ টেক্সট (ভগ্নাংশ হলে (লব/হর))।"""
    out = []
    for payload, kind in items:
        if kind == "frac":
            num, den = payload
            out.append("(" + "".join(t for t, _ in num) + "/" + "".join(t for t, _ in den) + ")")
        else:
            out.append(payload)
    return "".join(out)


def _safe_name(name: str | None) -> str:
    base = re.sub(r"\.[^.]*$", "", name or "")
    base = re.sub(r"[^A-Za-z0-9_-]+", "", base)
    return (base or "bijoy") + "_bijoy.docx"


# --------------------------------------------------------------------------- routes
@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(
        path=BASE_DIR / "favicon.ico",
        media_type="image/x-icon"
    )

@app.get("/favicon.png", include_in_schema=False)
async def favicon():
    return FileResponse(
        path=BASE_DIR / "favicon.png",
        media_type="image/x-icon"
    )

@app.get("/favicon.svg", include_in_schema=False)
async def favicon():
    return FileResponse(
        path=BASE_DIR / "favicon.svg",
        media_type="image/x-icon"
    )

@app.get("/robots.txt", include_in_schema=False)
async def favicon():
    return FileResponse(
        path=BASE_DIR / "robots.txt",
        media_type="text/plain"
    )

@app.get("/sitemap.xml", include_in_schema=False)
async def favicon():
    return FileResponse(
        path=BASE_DIR / "sitemap.xml",
        media_type="text/plain"
    )


@app.get("/fonts/{name}", include_in_schema=False)
def font_file(name: str):
    types = {"SutonnyMJ.woff2": "font/woff2", "SutonnyMJ.ttf": "font/ttf"}
    if name not in types:
        raise HTTPException(status_code=404)
    return FileResponse(
        path=BASE_DIR / "fonts" / name,
        media_type=types[name],
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@app.get("/", response_class=HTMLResponse)
def home():
    return HTMLResponse((BASE_DIR / "index.html").read_text(encoding="utf-8"))


@app.post("/api/convert")
def api_convert(body: TextIn):
    lines, missing = _convert(_check(body.text))
    return {"output": "\n".join(_plain(items) for items in lines), "missing": missing}


@app.post("/api/docx")
def api_docx(body: TextIn):
    lines, _ = _convert(_check(body.text))
    buf = io.BytesIO()
    conv.build_docx(lines, buf)
    return Response(
        content=buf.getvalue(),
        media_type=DOCX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{_safe_name(body.filename)}"'},
    )
