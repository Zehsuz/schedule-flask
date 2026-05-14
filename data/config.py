"""
Краткое описание: Модуль конфигурации приложения. Загружает переменные окружения из .env-файла
    и предоставляет единый объект Config для бота и веб-приложения.
Автор: Захаров Захар
"""

import logging
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# data/ → project root
_DATA_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_DATA_DIR)

load_dotenv(os.path.join(_ROOT_DIR, '.env'))


@dataclass
class Config:
    """
    Краткое описание: Класс конфигурации приложения. Хранит токен бота, список ID
        администраторов и пути к файлам данных. Значения считываются из переменных окружения.
    Автор: Захаров Захар
    """

    BOT_TOKEN: str = field(default_factory=lambda: os.getenv('BOT_TOKEN', '').strip())

    ADMIN_IDS: list = field(default_factory=lambda:
        [int(x.strip()) for x in os.getenv('ADMIN_IDS', '').split(',') if x.strip()]
        if os.getenv('ADMIN_IDS') else []
    )

    DATABASE_URL: str = field(default_factory=lambda: os.path.join(
        _DATA_DIR, os.getenv('DATABASE_URL', 'schedule.db').strip()
    ))

    GROUPS_DIR: str = field(default_factory=lambda: os.path.join(_DATA_DIR, 'groups'))

    SUBSTITUTIONS_DIR: str = field(default_factory=lambda: os.path.join(_DATA_DIR, 'substitutions'))

    def __post_init__(self):
        """Валидация конфигурации после инициализации."""
        logger.info("[Config]: Инициализация — загрузка конфигурации из .env")

        if not self.BOT_TOKEN:
            logger.warning("[Config]: BOT_TOKEN не задан — бот недоступен, только веб")

        if not self.ADMIN_IDS:
            logger.warning("[Config]: ADMIN_IDS не заданы — панель администратора недоступна")

        logger.info(f"[Config]: Конфигурация загружена — db={self.DATABASE_URL}")


config = Config()
