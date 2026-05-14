"""
Краткое описание: Обработчики команд запуска бота. Регистрирует нового пользователя
    при первом обращении и показывает приветственное сообщение и список команд.
Автор: Захаров Захар
"""

import logging
from datetime import datetime

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from data.config import config
from data.database.database import Database
from keyboards.reply import main_keyboard

logger = logging.getLogger(__name__)
router = Router()
db = Database()


@router.message(CommandStart())
async def cmd_start(message: Message):
    """
    Обрабатывает команду /start.
    Регистрирует нового пользователя в БД при первом обращении,
    затем отправляет приветственное сообщение с главной клавиатурой.

    :param message: входящее сообщение от пользователя
    """
    user = message.from_user
    logger.info(f"[StartHandler]: /start — пользователь id={user.id} @{user.username}")

    try:
        cursor = db.get_cursor()

        logger.debug(f"[StartHandler]: Поиск пользователя в БД — id={user.id}")
        cursor.execute('SELECT id FROM users WHERE telegram_id = ?', (user.id,))

        if not cursor.fetchone():
            now = datetime.now().isoformat()
            level = 2 if user.id in config.ADMIN_IDS else 0
            cursor.execute(
                'INSERT INTO users (telegram_id, username, first_name, last_name, '
                'moderation_level, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (user.id, user.username, user.first_name, user.last_name, level, now, now),
            )
            db.commit()
            logger.info(f"[StartHandler]: Новый пользователь зарегистрирован — id={user.id}, level={level}")
        else:
            logger.debug(f"[StartHandler]: Пользователь уже существует — id={user.id}")

        await message.answer(
            "👋 Привет! Это бот с расписанием Электростальского колледжа\n\n"
            "📚 <b>Что тут есть:</b>\n"
            "• 📅 Расписание на сегодня, завтра и всю неделю\n"
            "• 🎯 Автоматический учет желтой и зеленой недель\n"
            "• 👥 Выбор своей учебной группы\n\n"
            "📢 <b>Телеграм-канал:</b> @ElCollegeScheduleBotInfo\n\n"
            "⚡ Бот <b>неофициальный</b> и находится в разработке — могут быть баги.\n\n"
            "👉 Нажимай кнопки ниже или пиши /setgroup чтобы выбрать группу!",
            reply_markup=main_keyboard(),
        )
        logger.info(f"[StartHandler]: Приветствие отправлено — id={user.id}")

    except Exception as e:
        logger.error(f"[StartHandler]: Ошибка обработки /start для id={user.id} — {e}")
        await message.answer("❌ Произошла ошибка. Попробуйте позже.")


@router.message(Command('help'))
async def cmd_help(message: Message):
    """
    Обрабатывает команду /help.
    Показывает список доступных команд. Для администраторов добавляет раздел с
    административными командами.

    :param message: входящее сообщение от пользователя
    """
    user = message.from_user
    is_admin = user.id in config.ADMIN_IDS
    logger.info(f"[StartHandler]: /help — пользователь id={user.id}, is_admin={is_admin}")

    try:
        text = (
            "📖 <b>Список команд:</b>\n\n"
            "/start — Запустить бота\n"
            "/today — Расписание на сегодня\n"
            "/tomorrow — Расписание на завтра\n"
            "/week — Расписание на неделю\n"
            "/profile — Ваш профиль\n"
            "/setgroup — Выбрать группу\n"
        )

        if is_admin:
            text += (
                "\n<b>Для администраторов:</b>\n"
                "/admin — Панель администратора\n"
                "/users — Список пользователей\n"
                "/stats — Статистика\n"
                "/broadcast — Рассылка\n"
                "/substitution — Загрузить замены\n"
                "/clear_substitutions — Очистить старые замены\n"
                "/clear_all_substitutions — Очистить все замены\n"
            )

        text += "\n<b>Или используйте кнопки меню!</b>"
        await message.answer(text)
        logger.debug(f"[StartHandler]: Справка отправлена — id={user.id}")

    except Exception as e:
        logger.error(f"[StartHandler]: Ошибка обработки /help для id={user.id} — {e}")
        await message.answer("❌ Произошла ошибка.")
