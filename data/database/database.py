"""
Краткое описание: Модуль работы с базой данных SQLite. Содержит класс Database,
    реализующий подключение к БД и CRUD-операции для пользователей, групп и расписания.
Автор: Захаров Захар
"""

import logging
import sqlite3
from datetime import datetime
from typing import Optional

from data.config import config

logger = logging.getLogger(__name__)


class Database:
    """
    Краткое описание: Класс для работы с базой данных SQLite. Отвечает за создание
        соединения, инициализацию таблиц и предоставление курсора для запросов.
    Автор: Захаров Захар
    """

    def __init__(self):
        """Инициализация — устанавливает соединение с базой данных."""
        logger.info(f"[Database]: Инициализация — подключение к {config.DATABASE_URL}")
        self.conn = None
        self._connect()

    def _connect(self):
        """
        Устанавливает соединение с файлом базы данных SQLite.
        WAL-режим позволяет боту и веб-серверу работать с одним файлом одновременно:
        множество читателей не блокируют друг друга и не мешают единственному писателю.
        """
        try:
            self.conn = sqlite3.connect(config.DATABASE_URL, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("PRAGMA busy_timeout=5000")
            logger.info(f"[Database]: Соединение установлено (WAL) — {config.DATABASE_URL}")
        except Exception as e:
            logger.error(f"[Database]: Ошибка соединения — {e}")
            raise

    def init_db(self):
        """
        Создаёт все таблицы БД при их отсутствии.
        Вызывается один раз при запуске приложения.
        """
        logger.info("[Database]: Инициализация таблиц — начало")
        try:
            cursor = self.conn.cursor()

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS groups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Telegram-пользователи (для бота)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER UNIQUE NOT NULL,
                    username TEXT,
                    first_name TEXT,
                    last_name TEXT,
                    moderation_level INTEGER DEFAULT 0,
                    group_id INTEGER,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (group_id) REFERENCES groups (id)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS schedule (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    group_id INTEGER,
                    week_type INTEGER DEFAULT 0,
                    day_of_week INTEGER NOT NULL,
                    lesson_number INTEGER NOT NULL,
                    subject TEXT NOT NULL,
                    teacher TEXT,
                    classroom TEXT,
                    start_time TEXT,
                    end_time TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (group_id) REFERENCES groups (id)
                )
            ''')

            # Веб-пользователи (регистрация по email)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS web_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    username TEXT,
                    group_id INTEGER,
                    is_admin INTEGER DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (group_id) REFERENCES groups (id)
                )
            ''')

            self.conn.commit()
            logger.info("[Database]: Инициализация таблиц — завершена успешно")
        except Exception as e:
            logger.error(f"[Database]: Ошибка инициализации таблиц — {e}")
            raise

    # ── ОБЩИЕ ────────────────────────────────────────────────────────────────

    def get_cursor(self):
        """
        Возвращает курсор текущего соединения.

        :return: sqlite3.Cursor
        """
        return self.conn.cursor()

    def commit(self):
        """Фиксирует текущую транзакцию."""
        self.conn.commit()
        logger.debug("[Database]: Транзакция зафиксирована")

    def sync_groups_from_xlsx(self) -> int:
        """
        Читает имена групп из xlsx-файлов в GROUPS_DIR и добавляет отсутствующие в таблицу groups.
        Вызывается при каждом старте — безопасно повторять (INSERT OR IGNORE).

        :return: количество добавленных новых групп
        """
        import os
        groups_dir = config.GROUPS_DIR
        if not os.path.exists(groups_dir):
            logger.warning(f"[Database]: Каталог групп не найден — {groups_dir}")
            return 0
        try:
            names = [
                f.replace('.xlsx', '').replace('_', ' ')
                for f in os.listdir(groups_dir)
                if f.endswith('.xlsx')
            ]
            cursor = self.get_cursor()
            added = 0
            for name in names:
                cursor.execute('INSERT OR IGNORE INTO groups (name) VALUES (?)', (name,))
                if cursor.rowcount:
                    added += 1
            self.commit()
            logger.info(f"[Database]: Синхронизация групп — всего {len(names)}, добавлено {added}")
            return added
        except Exception as e:
            logger.error(f"[Database]: Ошибка синхронизации групп — {e}")
            return 0

    def get_all_groups(self):
        """
        Возвращает все учебные группы, отсортированные по имени.

        :return: list[sqlite3.Row]
        """
        logger.info("[Database]: Запрос — получение всех групп")
        try:
            cursor = self.conn.cursor()
            cursor.execute('SELECT id, name FROM groups ORDER BY name')
            result = cursor.fetchall()
            logger.debug(f"[Database]: Результат — получено {len(result)} групп")
            return result
        except Exception as e:
            logger.error(f"[Database]: Ошибка получения групп — {e}")
            return []

    def close(self):
        """Закрывает соединение с базой данных."""
        if self.conn:
            self.conn.close()
            logger.info("[Database]: Соединение закрыто")

    # ── ВЕБ-ПОЛЬЗОВАТЕЛИ ─────────────────────────────────────────────────────

    def create_web_user(self, email: str, password_hash: str,
                        username: Optional[str] = None, is_admin: int = 0) -> Optional[int]:
        """
        Создаёт нового веб-пользователя.

        :param email: адрес электронной почты (уникальный, приводится к нижнему регистру)
        :param password_hash: bcrypt-хэш пароля
        :param username: отображаемое имя (необязательно)
        :param is_admin: 1 если администратор, иначе 0
        :return: id созданного пользователя или None если email уже занят
        """
        try:
            cursor = self.get_cursor()
            now = datetime.now().isoformat()
            cursor.execute(
                'INSERT INTO web_users (email, password_hash, username, is_admin, created_at, updated_at) '
                'VALUES (?, ?, ?, ?, ?, ?)',
                (email.lower().strip(), password_hash, username, is_admin, now, now),
            )
            self.commit()
            user_id = cursor.lastrowid
            logger.info(f"[Database]: Веб-пользователь создан — id={user_id}, email={email}")
            return user_id
        except sqlite3.IntegrityError:
            logger.warning(f"[Database]: Email уже занят — {email}")
            return None
        except Exception as e:
            logger.error(f"[Database]: Ошибка создания веб-пользователя — {e}")
            return None

    def get_web_user_by_email(self, email: str):
        """
        Ищет веб-пользователя по email.

        :param email: адрес электронной почты
        :return: sqlite3.Row с полями web_users + group_name, или None
        """
        try:
            cursor = self.get_cursor()
            cursor.execute(
                'SELECT wu.*, g.name as group_name FROM web_users wu '
                'LEFT JOIN groups g ON wu.group_id = g.id WHERE wu.email = ?',
                (email.lower().strip(),),
            )
            return cursor.fetchone()
        except Exception as e:
            logger.error(f"[Database]: Ошибка поиска по email — {e}")
            return None

    def get_web_user_by_id(self, user_id: int):
        """
        Возвращает веб-пользователя по id.

        :param user_id: первичный ключ в таблице web_users
        :return: sqlite3.Row с полями web_users + group_name, или None
        """
        try:
            cursor = self.get_cursor()
            cursor.execute(
                'SELECT wu.*, g.name as group_name FROM web_users wu '
                'LEFT JOIN groups g ON wu.group_id = g.id WHERE wu.id = ?',
                (user_id,),
            )
            return cursor.fetchone()
        except Exception as e:
            logger.error(f"[Database]: Ошибка поиска по id — {e}")
            return None

    def update_web_user_profile(self, user_id: int,
                                 username: Optional[str], group_id: Optional[int]):
        """
        Обновляет отображаемое имя и выбранную группу пользователя.

        :param user_id: id пользователя
        :param username: новое имя (None — очищает)
        :param group_id: id группы из таблицы groups, или None
        """
        try:
            cursor = self.get_cursor()
            now = datetime.now().isoformat()
            cursor.execute(
                'UPDATE web_users SET username = ?, group_id = ?, updated_at = ? WHERE id = ?',
                (username, group_id, now, user_id),
            )
            self.commit()
            logger.info(f"[Database]: Профиль обновлён — id={user_id}, username={username}, group_id={group_id}")
        except Exception as e:
            logger.error(f"[Database]: Ошибка обновления профиля — {e}")
            raise

    def count_admins(self) -> int:
        """
        Возвращает количество администраторов в таблице web_users.

        :return: целое число
        """
        try:
            cursor = self.get_cursor()
            cursor.execute('SELECT COUNT(*) as n FROM web_users WHERE is_admin = 1')
            return cursor.fetchone()['n']
        except Exception as e:
            logger.error(f"[Database]: Ошибка подсчёта администраторов — {e}")
            return 0
