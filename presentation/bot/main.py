"""
Краткое описание: Точка входа Telegram-бота. Инициализирует базу данных, создаёт
    экземпляры Bot и Dispatcher aiogram, подключает все роутеры и запускает polling.
Автор: Захаров Захар
"""

import asyncio
import logging
import os
import sys

# Корень проекта в sys.path для абсолютных импортов (data.*, domain.*)
_BOT_DIR = os.path.dirname(os.path.abspath(__file__))          # presentation/bot/
_ROOT_DIR = os.path.dirname(os.path.dirname(_BOT_DIR))          # final_version_project/
sys.path.insert(0, _ROOT_DIR)
sys.path.insert(0, _BOT_DIR)  # для импортов handlers, keyboards внутри bot/

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from data.config import config
from data.database.database import Database
from handlers import router

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


async def notify_admins(bot: Bot):
    """
    Отправляет уведомление о запуске всем администраторам.

    :param bot: экземпляр Bot для отправки сообщений
    """
    logger.info(f"[Main]: Уведомление администраторов — кол-во={len(config.ADMIN_IDS)}")
    for admin_id in config.ADMIN_IDS:
        try:
            await bot.send_message(admin_id, "🚀 <b>Бот расписания запущен!</b>")
            logger.debug(f"[Main]: Уведомление отправлено — admin_id={admin_id}")
        except Exception as e:
            logger.error(f"[Main]: Ошибка уведомления администратора id={admin_id} — {e}")


async def main():
    """Инициализирует все компоненты и запускает polling."""
    logger.info("[Main]: Запуск приложения — начало инициализации")

    if not config.BOT_TOKEN:
        logger.error("[Main]: Ошибка — BOT_TOKEN не задан в .env, завершение")
        sys.exit(1)

    try:
        db = Database()
        db.init_db()
        db.sync_groups_from_xlsx()
        logger.info("[Main]: База данных инициализирована")
    except Exception as e:
        logger.error(f"[Main]: Ошибка инициализации базы данных — {e}")
        sys.exit(1)

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    dp = Dispatcher()
    dp.include_router(router)
    logger.info("[Main]: Dispatcher и роутеры настроены")

    await notify_admins(bot)

    logger.info("[Main]: Запуск polling — бот готов к приёму сообщений")
    try:
        await dp.start_polling(bot, drop_pending_updates=True)
    except Exception as e:
        logger.error(f"[Main]: Критическая ошибка polling — {e}")
        raise
    finally:
        logger.info("[Main]: Polling завершён — завершение работы бота")
        await bot.session.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("[Main]: Бот остановлен пользователем (Ctrl+C)")
