"""API nội bộ cho giao diện. Chỉ nghe trên máy này; mỗi lần mở app có một mã riêng để trang web khác không gọi được."""

import json
import logging
import os
import platform
import secrets
from datetime import datetime
from pathlib import Path
from queue import Queue
from threading import Thread
from typing import Annotated
from urllib.parse import quote

import pandas as pd
import psutil
from fastapi import Body, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agents.analysis_agent import analyze_industry, missing_companies, search_companies
from agents.news_agent import analyze_news, read_pdf
from config import APP_DIR, HORIZONS, LLM_PROVIDERS, USER_DIR, VERSION
from core import chat, settings, storage, word
from core.custom_commodity import add_commodity, all_prices, commodities, related_industries, remove_commodity
from core.data_loader import load_market, read_upload
from core.forecast_service import forecast, forecast_note
from core.llm_client import LLMError
from core.search import SearchError, rank, search_news
from models import foundation

KNOWN_ERRORS = (ValueError, ConnectionError, LLMError, SearchError)
HISTORY_DAYS = 1300  # khoảng 5 năm giao dịch
COOKIE = "phien"
Upload = Annotated[UploadFile | None, File()]


def create_app(token: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def only_this_window(request: Request, call_next):
        if request.url.hostname not in ("127.0.0.1", "localhost"):
            return JSONResponse({"error": "Địa chỉ không hợp lệ."}, 403)
        if request.url.path.startswith("/api/") and not secrets.compare_digest(request.cookies.get(COOKIE, ""), token):
            return JSONResponse({"error": "Mở lại ứng dụng để tiếp tục."}, 403)
        return await call_next(request)

    @app.exception_handler(ValueError)
    @app.exception_handler(ConnectionError)
    async def known(_, e):
        return JSONResponse({"error": str(e)}, 400)

    @app.exception_handler(Exception)
    async def unexpected(_, e):
        logging.error("Lỗi không mong đợi", exc_info=e)
        return JSONResponse({"error": UNEXPECTED}, 500)

    @app.get("/open/{given}")
    def open_window(given: str):
        """Địa chỉ mà cửa sổ app mở đầu tiên: đổi mã trên đường dẫn lấy cookie."""
        if not secrets.compare_digest(given, token):
            return JSONResponse({"error": "Mở lại ứng dụng để tiếp tục."}, 403)
        reply = RedirectResponse("/")
        reply.set_cookie(COOKIE, token, httponly=True, samesite="strict")
        return reply

    # ---------- trạng thái chung ----------

    @app.get("/api/state")
    def state():
        custom, uploads = storage.items("custom_commodities"), storage.items("uploads")
        return {
            "version": VERSION,
            "commodities": [
                {"id": c, "name": i["name"], "unit": i["unit"], "contract": i["contract"], "yahoo": i["yahoo"],
                 "custom": c in custom, "uploaded": c in uploads,
                 "industries": related_industries(c), "own_companies": storage.items("custom_enterprises").get(c, "")}
                for c, i in commodities().items()
            ],
            "horizons": {str(h): label for h, label in HORIZONS.items()},
            "keys": {k: {"label": label, "set": bool(settings.api_key(k))} for k, label in settings.KEY_NAMES.items()},
            "providers": [{"id": p, "label": i["label"], "model": i["model"], "ready": bool(settings.api_key(i["key"]))}
                          for p, i in LLM_PROVIDERS.items()],
            "provider": settings.current_provider(),
            "saved": {kind: {c: e["time"].isoformat(timespec="minutes") for c, e in storage.items(kind).items()}
                      for kind in ("news", "companies")},
            "machine": machine(),
            "ui": settings.preference("ui", {}),
        }

    @app.get("/api/market")
    def market(saved: bool = False, reload: bool = False):
        """`saved` trả ngay giá đã lưu trên máy; không thì tải giá mới từ Yahoo."""
        if reload:
            load_market.clear()
        prices = all_prices(saved_only=saved)
        return {c: _series(df.tail(HISTORY_DAYS)) for c, df in prices.items()}

    @app.post("/api/provider")
    def set_provider(provider: Annotated[str, Body(embed=True)]):
        if provider not in LLM_PROVIDERS:
            raise ValueError("Không có nhà cung cấp này.")
        settings.set_preference("llm_provider", provider)
        return state()

    @app.post("/api/chronos")
    def set_chronos(on: Annotated[bool, Body(embed=True)]):
        settings.set_preference("chronos", "auto" if on else "off")
        return state()

    @app.post("/api/keys/{name}")
    def set_key(name: str, value: Annotated[str, Body(embed=True)]):
        if name not in settings.KEY_NAMES:
            raise ValueError("Không có dịch vụ này.")
        value = value.strip()
        if value and (error := settings.check_api_key(name, value)):
            raise ValueError(error)
        settings.set_api_key(name, value)
        return state()

    @app.post("/api/ui")
    def set_ui(values: Annotated[dict, Body()]):
        """Kích thước các khung và lựa chọn hiển thị; nhớ ở đây vì mỗi lần mở app dùng một cổng khác."""
        settings.set_preference("ui", {**settings.preference("ui", {}), **values})
        return {}

    @app.post("/api/folder")
    def open_folder():
        os.startfile(USER_DIR)
        return {}

    # ---------- mặt hàng ----------

    @app.post("/api/commodities")
    def new_commodity(ticker: Annotated[str, Body()], name: Annotated[str, Body()], name_en: Annotated[str, Body()] = "", unit: Annotated[str, Body()] = ""):
        if not (ticker.strip() and name.strip()):
            raise ValueError("Nhập mã và tên mặt hàng.")
        return {"id": add_commodity(ticker, name, name_en, unit), "state": state()}

    @app.delete("/api/commodities/{cid}")
    def delete_commodity(cid: str):
        if cid not in storage.items("custom_commodities"):
            raise ValueError("Chỉ xoá được mặt hàng bạn tự thêm.")
        remove_commodity(cid)
        return state()

    @app.post("/api/companies-list/{cid}")
    def set_companies(cid: str, text: Annotated[str, Body(embed=True)]):
        known_commodity(cid)
        storage.save("custom_enterprises", cid, text)
        return state()

    @app.post("/api/prices/{cid}")
    def upload_prices(cid: str, file: UploadFile, save: Annotated[bool, Form()] = False):
        """Đọc thử file giá để người dùng xem lại; `save` thì dùng luôn."""
        known_commodity(cid)
        df, skipped = read_upload(_Named(file))
        if save:
            storage.save("uploads", cid, df)
        last = df.iloc[-1]
        return {"days": len(df), "first": f"{df['date'].iloc[0]:%Y-%m-%d}", "last": f"{last['date']:%Y-%m-%d}",
                "close": float(last["close"]), "skipped": skipped, "series": _series(df.tail(HISTORY_DAYS))}

    @app.delete("/api/prices/{cid}")
    def delete_prices(cid: str):
        storage.remove("uploads", known_commodity(cid))
        return state()

    # ---------- dự báo và báo cáo ----------

    @app.post("/api/forecast/{cid}")
    def run_forecast(cid: str):
        known_commodity(cid)

        def job(report):
            try:
                return forecast(cid, report)
            except KeyError:
                raise ValueError("Mặt hàng này chưa có giá.") from None
        return stream(job)

    @app.get("/api/report/{kind}/{cid}")
    def saved_report(kind: str, cid: str):
        return _entry(kind, cid)

    @app.post("/api/news/{cid}")
    def run_news(cid: str, days: Annotated[int, Form()] = 7, vietnam: Annotated[bool, Form()] = True, world: Annotated[bool, Form()] = True,
                 note: Annotated[str, Form()] = "", consent: Annotated[bool, Form()] = False, pdf: Upload = None):
        info = known_commodity(cid, full=True)
        pdf_text = attachments(pdf, note, consent)

        def job(report):
            report("Đang tìm tin")
            found, warning = search_news(info["name"], info["name_en"], days, vietnam, world)
            if not found and not pdf_text:
                raise ValueError(f"Không có tin nào trong {days} ngày qua." + (" Thử chọn 30 ngày." if days < 30 else ""))
            summary, error = None, ""
            if settings.current_provider():
                report(f"Đang đọc {len(found)} bài và viết tóm tắt, có thể mất một phút")
                try:
                    summary = analyze_news(info["name"], found, pdf_text, note)
                except LLMError as e:
                    error = str(e)  # vẫn giữ danh sách tin đã tìm được
            storage.save("news", cid, {"report": summary, "sources": found, "warning": warning, "error": error, "time": datetime.now()})
            storage.remove("chats", f"news_{cid}")
            return _entry("news", cid)
        return stream(job)

    @app.post("/api/companies/{cid}")
    def run_companies(cid: str, chosen: Annotated[str, Form()], note: Annotated[str, Form()] = "", consent: Annotated[bool, Form()] = False, pdf: Upload = None):
        info = known_commodity(cid, full=True)
        names = [n.strip() for n in json.loads(chosen) if n.strip()]
        if not names:
            raise ValueError("Chọn ít nhất một doanh nghiệp.")
        pdf_text = attachments(pdf, note, consent)

        def job(report):
            listed = related_industries(cid)
            known_names = {e for i in listed for e in i["doanh_nghiep"]}
            picked = [{"nganh": i["nganh"], "doanh_nghiep": [e for e in i["doanh_nghiep"] if e in names]} for i in listed]
            picked.append({"nganh": "Doanh nghiệp được thêm", "doanh_nghiep": [n for n in names if n not in known_names]})
            picked = [i for i in picked if i["doanh_nghiep"]]
            report("Đang tìm thông tin ngành và doanh nghiệp")
            found, warning = search_companies(info["name"], picked)
            sources = rank(found + storage.items("news").get(cid, {}).get("sources", []))
            try:
                kind = "file giá người dùng tải lên" if cid in storage.items("uploads") else f"{info['contract']}; giá sàn quốc tế, không phải giá mua bán tại Việt Nam"
                outlook = forecast_note(forecast(cid, report), info["unit"], kind)
            except (KeyError, ValueError, ConnectionError):
                outlook = ""  # không có giá thì báo cáo vẫn viết được, chỉ thiếu phần dự báo
            report(f"Đang đánh giá {len(names)} doanh nghiệp, có thể mất hai phút")
            result = analyze_industry(info["name"], picked, sources, outlook, pdf_text, note)
            storage.save("companies", cid, {"report": result, "sources": sources, "warning": warning,
                                            "skipped": missing_companies(result, picked), "time": datetime.now()})
            storage.remove("chats", f"companies_{cid}")
            return _entry("companies", cid)
        return stream(job)

    @app.post("/api/chat/{kind}/{cid}")
    def ask(kind: str, cid: str, question: Annotated[str, Body()], web: Annotated[bool, Body()] = False):
        _entry(kind, cid)
        if not question.strip():
            raise ValueError("Nhập câu hỏi.")
        return stream(lambda report: [report("Đang tìm trên web và trả lời" if web else "Đang trả lời"), _chat(chat.ask(kind, cid, question.strip(), web))][1])

    @app.get("/api/word/{kind}/{cid}")
    def export_word(kind: str, cid: str):
        _entry(kind, cid)
        entry, name = storage.items(kind)[cid], commodities()[cid]["name"]
        if not entry["report"]:
            raise ValueError("Chưa có báo cáo để xuất.")
        body = (word.news_docx if kind == "news" else word.companies_docx)(name, entry)
        title = f"{'Tin tức' if kind == 'news' else 'Doanh nghiệp'} {name} {entry['time']:%Y-%m-%d}.docx".replace("/", "-")
        return Response(body, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(title)}"})

    web = APP_DIR / "web" / "dist"
    if web.exists():
        @app.get("/")
        def index():
            return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})

        app.mount("/", StaticFiles(directory=web))
    return app


UNEXPECTED = f"Có lỗi không mong đợi. Chi tiết nằm trong file {Path('nhat-ky.log')} ở thư mục dữ liệu."


class _Named:
    """Đưa file của FastAPI về dạng read_upload cần: có name và read()."""

    def __init__(self, upload: UploadFile):
        self.name, self._file = upload.filename or "", upload.file

    def __getattr__(self, name):
        return getattr(self._file, name)


def stream(job) -> StreamingResponse:
    """Chạy `job(report)` ở luồng riêng, gửi từng dòng JSON: {"stage"} khi đang làm, cuối cùng {"result"} hoặc {"error"}."""
    lines: Queue = Queue()

    def work():
        try:
            lines.put({"result": job(lambda stage: lines.put({"stage": stage}))})
        except KNOWN_ERRORS as e:
            lines.put({"error": str(e)})
        except Exception:
            logging.exception("Lỗi không mong đợi")
            lines.put({"error": UNEXPECTED})

    def read():
        while True:
            line = lines.get()
            yield json.dumps(line, ensure_ascii=False) + "\n"
            if "stage" not in line:
                return

    Thread(target=work, daemon=True).start()
    return StreamingResponse(read(), media_type="application/x-ndjson")


def known_commodity(cid: str, full: bool = False):
    info = commodities().get(cid)
    if info is None:
        raise ValueError("Không có mặt hàng này.")
    return info if full else cid


def attachments(pdf: UploadFile | None, note: str, consent: bool) -> str:
    """Chữ trong PDF. Có tài liệu hoặc ghi chú mà chưa xác nhận được phép gửi ra ngoài thì từ chối."""
    if (pdf or note.strip()) and not consent:
        raise ValueError("Xác nhận tài liệu và ghi chú được phép gửi ra ngoài rồi chạy lại.")
    return read_pdf(pdf.file) if pdf else ""


def _entry(kind: str, cid: str) -> dict:
    """Báo cáo đã lưu, bỏ nội dung bài gốc cho nhẹ."""
    entry = storage.items(kind).get(cid) if kind in ("news", "companies") else None
    if entry is None:
        raise ValueError("Chưa có báo cáo nào được lưu.")
    return {
        **entry, "time": entry["time"].isoformat(timespec="minutes"), "sources": _sources(entry["sources"]),
        "report": entry["report"].model_dump() if isinstance(entry["report"], BaseModel) else None,
        "chat": _chat(storage.items("chats").get(f"{kind}_{cid}", [])),
    }


def _sources(items: list[dict]) -> list[dict]:
    return [{k: s[k] for k in ("title", "url", "source", "date")} for s in items]


def _chat(history: list[dict]) -> list[dict]:
    return [{**turn, "found": _sources(turn.get("found", []))} for turn in history]


def _series(df: pd.DataFrame) -> dict:
    volume = df["volume"].fillna(0) if "volume" in df else None
    return {
        "dates": df["date"].dt.strftime("%Y-%m-%d").tolist(), "close": df["close"].astype(float).round(6).tolist(),
        "volume": volume.astype(float).tolist() if volume is not None and volume.sum() > 0 else None,
    }


def machine() -> dict:
    card = foundation.gpu()
    return {
        "cpu_threads": os.cpu_count(), "ram_gb": round(psutil.virtual_memory().total / 2**30),
        "windows": platform.release(), "gpu": card and {"name": card["name"], "vram_gb": round(card["vram_mb"] / 1024)},
        "chronos": foundation.status(), "folder": str(USER_DIR),
    }
