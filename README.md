# Расписание ЭК

Система расписания Электростальского колледжа: Telegram-бот + веб-приложение.

## Быстрый старт

### 1. Клонировать и перейти в папку

```bash
git clone https://github.com/Zehsuz/schedule-flask.git
cd flask_schedule
```

### 2. Создать виртуальное окружение

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux / macOS
source .venv/bin/activate
```

### 3. Установить зависимости

```bash
pip install -r requirements.txt
```

### 4. Настроить окружение

```bash
cp .env.example .env
```

Откройте `.env` и заполните:

| Переменная | Описание |
|---|---|
| `BOT_TOKEN` | Токен бота от [@BotFather](https://t.me/BotFather) |
| `ADMIN_IDS` | Ваш Telegram ID (узнать у [@userinfobot](https://t.me/userinfobot)) |
| `SECRET_KEY` | Любая длинная случайная строка (для подписи сессий) |
| `ADMIN_EMAIL` | Email администратора веб-панели |
| `ADMIN_PASSWORD` | Пароль администратора (мин. 8 символов, буква + цифра) |

### 5. Запустить Telegram-бот

```bash
python presentation/bot/main.py
```

### 6. Запустить веб-приложение

```bash
uvicorn server.main:app --host 0.0.0.0 --port 8000
```

Откройте браузер: [http://localhost:8000](http://localhost:8000)

---

## Загрузка расписания

Файлы `.xlsx` групп лежат в `data/groups/`. Формат имени файла: `ГРУППА_ГОД-НОМ.xlsx`  
(пример: `ИСИП_24-01.xlsx`). Файл содержит два блока — жёлтая и зелёная недели.

## Загрузка замен (через бот)

1. Отправьте боту `.xlsx`-файл замен (будучи администратором)
2. Либо используйте веб-панель: [http://localhost:8000/admin](http://localhost:8000/admin)

## Аккаунт администратора

При первом запуске веб-сервера автоматически создаётся аккаунт администратора  
из переменных `ADMIN_EMAIL` и `ADMIN_PASSWORD` в `.env`.

---

## Структура проекта

```
final_version_project/
├── data/           — слой данных (БД, конфиг, файлы расписания)
├── domain/         — слой бизнес-логики (сервисы, аутентификация, утилиты)
├── presentation/   — слой представления (Telegram-бот)
└── server/         — слой сервера (REST API, веб-приложение FastAPI)
```

Подробнее — в [DEVELOPER.md](DEVELOPER.md).
