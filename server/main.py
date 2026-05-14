"""
Краткое описание: Точка входа веб-приложения. FastAPI-сервер с публичным просмотром
    расписания, регистрацией/авторизацией пользователей и панелью администратора.
Автор: Захаров Захар
"""

import logging
import os
import sys
from datetime import datetime, timedelta
from typing import Optional

from fastapi import FastAPI, Request, Form, UploadFile, File, Cookie
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import uvicorn

# Корень проекта в sys.path для абсолютных импортов (data.*, domain.*)
_SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_SERVER_DIR)
sys.path.insert(0, _ROOT_DIR)

from dotenv import load_dotenv
load_dotenv(os.path.join(_ROOT_DIR, ".env"))

from data.database.database import Database
from domain.services.schedule_service import ScheduleService
from domain.services.substitution_service import SubstitutionService
from domain.utils.helpers import get_week_color, get_week_display_name
from domain.auth import (
    hash_password, verify_password,
    create_session_token, decode_session_token,
    validate_email, validate_password, SESSION_MAX_AGE,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

SECRET_KEY = os.getenv("SECRET_KEY", "change-me-in-production-secret")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

app = FastAPI(title="Расписание ЭК")
templates = Jinja2Templates(directory=os.path.join(_SERVER_DIR, "templates"))

db = Database()
db.init_db()
db.sync_groups_from_xlsx()
schedule_service = ScheduleService()
substitution_service = SubstitutionService()

DAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]


# ── ХЕЛПЕРЫ ──────────────────────────────────────────────────────────────────

def week_ctx() -> dict:
    """Данные о текущей неделе для шаблонов."""
    wt = schedule_service.get_week_type()
    return {"week_type": wt, "week_emoji": get_week_color(wt), "week_name": get_week_display_name(wt)}


def get_current_user(session_token: Optional[str]):
    """Декодирует сессионный cookie и возвращает объект пользователя из БД."""
    if not session_token:
        return None
    user_id = decode_session_token(session_token, SECRET_KEY)
    return db.get_web_user_by_id(user_id) if user_id else None


def ctx(session_token: Optional[str]) -> dict:
    """Базовый контекст: неделя + текущий пользователь для всех шаблонов."""
    return {**week_ctx(), "current_user": get_current_user(session_token)}


def group_by_day(lessons: list) -> list:
    """Группирует пары по дням для шаблона недели."""
    by_day: dict = {}
    for lesson in lessons:
        d = lesson.get("day_of_week", 0)
        if 1 <= d <= 7:
            by_day.setdefault(d, []).append(lesson)
    return [{"day_num": d, "day_name": DAY_NAMES[d - 1], "lessons": by_day[d]} for d in sorted(by_day)]


# ── ЗАПУСК: СОЗДАНИЕ АДМИНИСТРАТОРА ──────────────────────────────────────────

@app.on_event("startup")
async def startup():
    """Создаёт учётную запись администратора из .env при первом запуске."""
    if db.count_admins() == 0:
        if ADMIN_EMAIL and ADMIN_PASSWORD:
            admin_id = db.create_web_user(
                email=ADMIN_EMAIL,
                password_hash=hash_password(ADMIN_PASSWORD),
                username="Администратор",
                is_admin=1,
            )
            if admin_id:
                logger.info(f"[Web]: Администратор создан — email={ADMIN_EMAIL}")
            else:
                logger.warning("[Web]: Администратор с таким email уже существует")
        else:
            logger.warning("[Web]: ADMIN_EMAIL / ADMIN_PASSWORD не заданы — создайте администратора вручную")


# ── ПУБЛИЧНЫЕ СТРАНИЦЫ ───────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index(request: Request, session_token: Optional[str] = Cookie(None)):
    groups = [{"id": g["id"], "name": g["name"]} for g in db.get_all_groups()]
    return templates.TemplateResponse("index.html", {"request": request, "groups": groups, **ctx(session_token)})


@app.get("/schedule", response_class=HTMLResponse)
async def schedule(request: Request, group: str, day: str = "today",
                   session_token: Optional[str] = Cookie(None)):
    if day not in ("today", "tomorrow", "week"):
        day = "today"

    if day == "today":
        lessons_raw = schedule_service.get_today_schedule(group)
        day_num = datetime.now().weekday() + 1
        day_label = f"Сегодня — {DAY_NAMES[day_num - 1]}"
        lessons_by_day = None
    elif day == "tomorrow":
        tomorrow = datetime.now() + timedelta(days=1)
        lessons_raw = schedule_service.get_tomorrow_schedule(group)
        day_num = tomorrow.weekday() + 1
        day_label = f"Завтра — {DAY_NAMES[day_num - 1]}"
        lessons_by_day = None
    else:
        lessons_raw = schedule_service.get_week_schedule(group)
        day_num = None
        day_label = "Вся неделя"
        lessons_by_day = group_by_day(lessons_raw)

    return templates.TemplateResponse("schedule.html", {
        "request": request,
        "group": group, "day": day, "day_label": day_label,
        "lessons": lessons_raw if day != "week" else [],
        "lessons_by_day": lessons_by_day,
        **ctx(session_token),
    })


@app.get("/substitutions", response_class=HTMLResponse)
async def substitutions(request: Request, session_token: Optional[str] = Cookie(None)):
    today = datetime.now().strftime("%Y-%m-%d")
    today_display = datetime.now().strftime("%d.%m.%Y")
    subs_list = []
    for g in db.get_all_groups():
        data = substitution_service.get_substitutions_for_group(g["name"], today)
        if data and data.get("substitutions"):
            subs_list.append({"group_name": g["name"], "substitutions": data["substitutions"]})

    return templates.TemplateResponse("substitutions.html", {
        "request": request, "subs_list": subs_list, "today_display": today_display,
        **ctx(session_token),
    })


# ── АВТОРИЗАЦИЯ ──────────────────────────────────────────────────────────────

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, session_token: Optional[str] = Cookie(None)):
    user = get_current_user(session_token)
    if user:
        return RedirectResponse(url="/profile", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request, **ctx(session_token)})


@app.get("/logout")
async def logout():
    resp = RedirectResponse(url="/", status_code=303)
    resp.delete_cookie("session_token")
    return resp


# ── REST API: РЕГИСТРАЦИЯ И ВХОД ──────────────────────────────────────────────

@app.post("/api/register")
async def api_register(request: Request):
    """
    Регистрация нового пользователя.
    Тело запроса: {email, username?, password}
    Ответ: {success, message}
    """
    body = await request.json()
    email = body.get("email", "").strip()
    username = body.get("username", "").strip() or None
    password = body.get("password", "")

    ok, err = validate_email(email)
    if not ok:
        return JSONResponse({"success": False, "message": err}, status_code=422)

    ok, err = validate_password(password)
    if not ok:
        return JSONResponse({"success": False, "message": err}, status_code=422)

    user_id = db.create_web_user(email, hash_password(password), username=username)
    if user_id is None:
        return JSONResponse({"success": False, "message": "Email уже зарегистрирован"}, status_code=409)

    logger.info(f"[Web/Register]: Новый пользователь — email={email}")
    token = create_session_token(user_id, SECRET_KEY)
    response = JSONResponse({"success": True, "message": "Регистрация прошла успешно"})
    response.set_cookie("session_token", token, httponly=True, max_age=SESSION_MAX_AGE, samesite="lax")
    return response


@app.post("/api/login")
async def api_login(request: Request):
    """
    Вход по email и паролю.
    Тело запроса: {email, password}
    Ответ: {success, message, is_admin}
    """
    body = await request.json()
    email = body.get("email", "").strip()
    password = body.get("password", "")

    user = db.get_web_user_by_email(email)
    if not user or not verify_password(password, user["password_hash"]):
        return JSONResponse({"success": False, "message": "Неверный email или пароль"}, status_code=401)

    logger.info(f"[Web/Login]: Вход — email={email}, is_admin={user['is_admin']}")
    token = create_session_token(user["id"], SECRET_KEY)
    response = JSONResponse({"success": True, "message": "Вход выполнен", "is_admin": bool(user["is_admin"])})
    response.set_cookie("session_token", token, httponly=True, max_age=SESSION_MAX_AGE, samesite="lax")
    return response


# ── REST API: ПРОФИЛЬ ─────────────────────────────────────────────────────────

@app.get("/api/profile")
async def api_get_profile(session_token: Optional[str] = Cookie(None)):
    """
    Возвращает профиль текущего пользователя.
    Требует авторизации (сессионный cookie).
    Ответ: {success, data: {id, email, username, group_id, group_name, is_admin, created_at}}
    """
    user = get_current_user(session_token)
    if not user:
        return JSONResponse({"success": False, "message": "Не авторизован"}, status_code=401)

    return JSONResponse({"success": True, "data": {
        "id": user["id"],
        "email": user["email"],
        "username": user["username"],
        "group_id": user["group_id"],
        "group_name": user["group_name"],
        "is_admin": bool(user["is_admin"]),
        "created_at": user["created_at"],
    }})


@app.put("/api/profile")
async def api_update_profile(request: Request, session_token: Optional[str] = Cookie(None)):
    """
    Обновляет имя пользователя и выбранную группу.
    Тело запроса: {username?, group_id?}
    Ответ: {success, message, data}
    """
    user = get_current_user(session_token)
    if not user:
        return JSONResponse({"success": False, "message": "Не авторизован"}, status_code=401)

    body = await request.json()
    username = body.get("username", "").strip() or None
    raw_group = body.get("group_id")
    group_id = int(raw_group) if raw_group else None

    db.update_web_user_profile(user["id"], username=username, group_id=group_id)
    updated = db.get_web_user_by_id(user["id"])

    return JSONResponse({"success": True, "message": "Профиль обновлён", "data": {
        "username": updated["username"],
        "group_id": updated["group_id"],
        "group_name": updated["group_name"],
    }})


# ── СТРАНИЦА ПРОФИЛЯ ──────────────────────────────────────────────────────────

@app.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request, session_token: Optional[str] = Cookie(None)):
    user = get_current_user(session_token)
    if not user:
        return RedirectResponse(url="/login?next=/profile", status_code=303)

    groups = [{"id": g["id"], "name": g["name"]} for g in db.get_all_groups()]
    return templates.TemplateResponse("profile.html", {
        "request": request, "groups": groups, **ctx(session_token),
    })


# ── ПАНЕЛЬ АДМИНИСТРАТОРА ─────────────────────────────────────────────────────

@app.get("/admin", response_class=HTMLResponse)
async def admin_page(request: Request, session_token: Optional[str] = Cookie(None)):
    user = get_current_user(session_token)
    if not user or not user["is_admin"]:
        return RedirectResponse(url="/login?next=/admin", status_code=303)

    c = db.get_cursor()
    c.execute("SELECT COUNT(*) as n FROM users")
    tg_users = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM web_users WHERE is_admin = 0")
    web_users = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM groups")
    groups = c.fetchone()["n"]

    return templates.TemplateResponse("admin.html", {
        "request": request,
        "stats": {"tg_users": tg_users, "web_users": web_users, "groups": groups},
        "message": None,
        **ctx(session_token),
    })


@app.post("/admin/upload", response_class=HTMLResponse)
async def admin_upload(
    request: Request,
    file: UploadFile = File(...),
    session_token: Optional[str] = Cookie(None),
):
    user = get_current_user(session_token)
    if not user or not user["is_admin"]:
        return RedirectResponse(url="/login?next=/admin", status_code=303)

    tmp = os.path.join(_ROOT_DIR, f"temp_web_{datetime.now().timestamp()}.xlsx")
    message = ""
    try:
        content = await file.read()
        with open(tmp, "wb") as f:
            f.write(content)
        ok = substitution_service.parse_and_save_substitutions(tmp)
        message = "✅ Замены успешно загружены!" if ok else "❌ Не удалось разобрать файл — проверьте формат"
        logger.info(f"[Web/Admin]: Загрузка замен — {'успех' if ok else 'ошибка'}")
    except Exception as e:
        message = f"❌ Ошибка: {e}"
        logger.error(f"[Web/Admin]: Ошибка загрузки замен — {e}")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

    c = db.get_cursor()
    c.execute("SELECT COUNT(*) as n FROM users")
    tg_users = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM web_users WHERE is_admin = 0")
    web_users = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM groups")
    groups = c.fetchone()["n"]

    return templates.TemplateResponse("admin.html", {
        "request": request,
        "stats": {"tg_users": tg_users, "web_users": web_users, "groups": groups},
        "message": message,
        **ctx(session_token),
    })


@app.post("/admin/clear", response_class=HTMLResponse)
async def admin_clear(
    request: Request,
    days: int = Form(7),
    session_token: Optional[str] = Cookie(None),
):
    user = get_current_user(session_token)
    if not user or not user["is_admin"]:
        return RedirectResponse(url="/login?next=/admin", status_code=303)

    substitution_service.clear_old_substitutions(days_to_keep=days)
    logger.info(f"[Web/Admin]: Очищены замены старше {days} дней")

    c = db.get_cursor()
    c.execute("SELECT COUNT(*) as n FROM users")
    tg_users = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM web_users WHERE is_admin = 0")
    web_users = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM groups")
    groups = c.fetchone()["n"]

    return templates.TemplateResponse("admin.html", {
        "request": request,
        "stats": {"tg_users": tg_users, "web_users": web_users, "groups": groups},
        "message": f"✅ Замены старше {days} дней удалены",
        **ctx(session_token),
    })


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
