"""
Краткое описание: Обработчики административных команд. Предоставляет функции просмотра
    пользователей, статистики, рассылки и управления заменами расписания.
Автор: Захаров Захар
"""

import logging
import os
from datetime import datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from data.config import config
from data.database.database import Database
from domain.services.substitution_service import SubstitutionService
from keyboards.inline import confirm_keyboard

logger = logging.getLogger(__name__)
router = Router()
db = Database()
substitution_service = SubstitutionService()


def _is_admin(user_id: int) -> bool:
    """
    Проверяет, является ли пользователь администратором.

    :param user_id: Telegram ID пользователя
    :return: True если пользователь в списке ADMIN_IDS
    """
    return user_id in config.ADMIN_IDS


@router.message(Command('admin'))
async def cmd_admin(message: Message):
    """
    Обрабатывает команду /admin.
    Показывает панель с перечнем доступных административных команд.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[AdminHandler]: /admin — пользователь id={user.id}")

    if not _is_admin(user.id):
        logger.debug(f"[AdminHandler]: Отказ в доступе — id={user.id}")
        await message.answer("❌ У вас нет доступа")
        return

    await message.answer(
        "👨‍💻 <b>Панель администратора</b>\n\n"
        "/users — Список пользователей\n"
        "/stats — Статистика\n"
        "/broadcast — Рассылка\n"
        "/substitution — Загрузить замены\n"
        "/clear_substitutions [дней] — Очистить старые замены\n"
        "/clear_all_substitutions — Очистить все замены"
    )


@router.message(Command('users'))
async def cmd_users(message: Message):
    """
    Обрабатывает команду /users.
    Выводит список всех пользователей с их данными.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[AdminHandler]: /users — пользователь id={user.id}")

    if not _is_admin(user.id):
        await message.answer("❌ У вас нет доступа")
        return

    try:
        logger.debug("[AdminHandler]: Запрос списка пользователей из БД")
        cursor = db.get_cursor()
        cursor.execute('SELECT * FROM users ORDER BY created_at DESC')
        users = cursor.fetchall()
        logger.debug(f"[AdminHandler]: Получено пользователей — {len(users)}")

        if not users:
            await message.answer("📭 Пользователей нет")
            return

        text = "👥 <b>Пользователи:</b>\n\n"
        for i, u in enumerate(users, 1):
            text += (
                f"{i}. ID: {u['telegram_id']}\n"
                f"   👤 {u['first_name']} {u['last_name'] or ''}\n"
                f"   📛 @{u['username'] or 'нет'}\n"
                f"   📅 {u['created_at'][:10]}\n"
                "   ───────────────\n"
            )

        # Разбиваем на части если сообщение превышает лимит Telegram (4096 символов)
        if len(text) > 4096:
            for i in range(0, len(text), 4096):
                await message.answer(text[i:i + 4096])
        else:
            await message.answer(text)

    except Exception as e:
        logger.error(f"[AdminHandler]: Ошибка /users — {e}")
        await message.answer("❌ Ошибка при получении списка пользователей")


@router.message(Command('stats'))
async def cmd_stats(message: Message):
    """
    Обрабатывает команду /stats.
    Показывает сводную статистику: кол-во пользователей, выбравших группу, групп в БД и новых за день.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[AdminHandler]: /stats — пользователь id={user.id}")

    if not _is_admin(user.id):
        await message.answer("❌ У вас нет доступа")
        return

    try:
        logger.debug("[AdminHandler]: Запрос статистики из БД")
        cursor = db.get_cursor()

        cursor.execute('SELECT COUNT(*) as n FROM users')
        total = cursor.fetchone()['n']

        cursor.execute('SELECT COUNT(*) as n FROM users WHERE group_id IS NOT NULL')
        with_group = cursor.fetchone()['n']

        cursor.execute('SELECT COUNT(*) as n FROM groups')
        groups = cursor.fetchone()['n']

        cursor.execute('SELECT COUNT(*) as n FROM users WHERE DATE(created_at) = DATE("now")')
        today = cursor.fetchone()['n']

        activity = round(with_group / total * 100, 1) if total > 0 else 0

        logger.debug(f"[AdminHandler]: Статистика — total={total}, with_group={with_group}, groups={groups}")
        await message.answer(
            f"📊 <b>Статистика</b>\n\n"
            f"👥 Всего пользователей: {total}\n"
            f"🎓 С выбранной группой: {with_group}\n"
            f"📚 Групп в базе: {groups}\n"
            f"🆕 Новых сегодня: {today}\n"
            f"📈 Активность: {activity}%"
        )

    except Exception as e:
        logger.error(f"[AdminHandler]: Ошибка /stats — {e}")
        await message.answer("❌ Ошибка при получении статистики")


@router.message(Command('broadcast'))
async def cmd_broadcast(message: Message):
    """
    Обрабатывает команду /broadcast <текст>.
    Рассылает сообщение всем пользователям бота.

    :param message: входящее сообщение с текстом рассылки в аргументах
    """
    user = message.from_user
    logger.info(f"[AdminHandler]: /broadcast — пользователь id={user.id}")

    if not _is_admin(user.id):
        await message.answer("❌ У вас нет доступа")
        return

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(
            "📢 <b>Рассылка</b>\n\n"
            "Использование: <code>/broadcast текст сообщения</code>"
        )
        return

    broadcast_text = args[1]

    try:
        logger.debug("[AdminHandler]: Запрос списка получателей рассылки")
        cursor = db.get_cursor()
        cursor.execute('SELECT telegram_id FROM users')
        users = cursor.fetchall()

        if not users:
            await message.answer("❌ Нет пользователей")
            return

        total = len(users)
        logger.info(f"[AdminHandler]: Начало рассылки — получателей={total}")

        progress = await message.answer(f"📢 Начинаем рассылку... 0/{total}")
        ok = fail = 0

        for u in users:
            try:
                await message.bot.send_message(
                    chat_id=u['telegram_id'],
                    text=f"📢 <b>Объявление:</b>\n\n{broadcast_text}",
                )
                ok += 1
            except Exception as send_err:
                logger.error(f"[AdminHandler]: Ошибка отправки рассылки для id={u['telegram_id']} — {send_err}")
                fail += 1

            # Обновляем прогресс каждые 10 отправок
            if (ok + fail) % 10 == 0:
                await progress.edit_text(f"📢 Рассылка... {ok + fail}/{total}")

        logger.info(f"[AdminHandler]: Рассылка завершена — успешно={ok}, ошибок={fail}")
        await progress.edit_text(
            f"📢 <b>Рассылка завершена!</b>\n\n"
            f"✅ Успешно: {ok}\n"
            f"❌ Ошибок: {fail}"
        )

    except Exception as e:
        logger.error(f"[AdminHandler]: Ошибка /broadcast — {e}")
        await message.answer("❌ Ошибка при выполнении рассылки")


@router.message(Command('substitution'))
async def cmd_substitution(message: Message):
    """
    Обрабатывает команду /substitution.
    Если к команде приложен документ — обрабатывает его как файл замен.
    Иначе показывает инструкцию по загрузке.

    :param message: входящее сообщение (может содержать документ)
    """
    user = message.from_user
    logger.info(f"[AdminHandler]: /substitution — пользователь id={user.id}")

    if not _is_admin(user.id):
        await message.answer("❌ У вас нет доступа")
        return

    if not message.document:
        await message.answer(
            "📎 <b>Загрузка замен</b>\n\n"
            "Отправьте .xlsx файл с заменами в этот чат."
        )
        return

    await _handle_substitution_document(message)


@router.message(F.document)
async def handle_document(message: Message):
    """
    Обрабатывает любой входящий документ от администратора как файл замен.

    :param message: входящее сообщение с документом
    """
    if not _is_admin(message.from_user.id):
        return
    logger.info(f"[AdminHandler]: Документ получен — id={message.from_user.id}, файл={message.document.file_name}")
    await _handle_substitution_document(message)


async def _handle_substitution_document(message: Message):
    """
    Скачивает файл замен, передаёт на парсинг и сообщает результат.

    :param message: сообщение с прикреплённым документом
    """
    doc = message.document
    if not doc.file_name.endswith(('.xlsx', '.xls')):
        await message.answer("❌ Нужен файл формата .xlsx")
        return

    tmp_path = f"temp_sub_{datetime.now().timestamp()}.xlsx"
    logger.debug(f"[AdminHandler]: Скачивание файла замен — {doc.file_name} → {tmp_path}")

    try:
        file = await message.bot.get_file(doc.file_id)
        await message.bot.download_file(file.file_path, tmp_path)
        logger.info(f"[AdminHandler]: Файл замен скачан — {tmp_path}")

        success = substitution_service.parse_and_save_substitutions(tmp_path)
        if success:
            await message.answer(
                "✅ <b>Замены загружены!</b>\n\nПри показе расписания они отобразятся с пометкой 🔄"
            )
            logger.info("[AdminHandler]: Замены успешно загружены и сохранены")
        else:
            await message.answer("❌ Ошибка при обработке файла. Проверьте формат.")
            logger.error("[AdminHandler]: Ошибка — парсинг файла замен вернул False")

    except Exception as e:
        logger.error(f"[AdminHandler]: Ошибка загрузки файла замен — {e}")
        await message.answer("❌ Не удалось обработать файл")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
            logger.debug(f"[AdminHandler]: Временный файл удалён — {tmp_path}")


@router.message(Command('clear_substitutions'))
async def cmd_clear_substitutions(message: Message):
    """
    Обрабатывает команду /clear_substitutions [дней].
    Запрашивает подтверждение перед удалением замен старше указанного числа дней.

    :param message: входящее сообщение; необязательный аргумент — число дней (по умолчанию 7)
    """
    user = message.from_user
    logger.info(f"[AdminHandler]: /clear_substitutions — пользователь id={user.id}")

    if not _is_admin(user.id):
        await message.answer("❌ У вас нет доступа")
        return

    args = message.text.split()
    days = 7
    if len(args) > 1:
        try:
            days = int(args[1])
            if days < 1:
                raise ValueError("Число дней должно быть положительным")
        except ValueError:
            await message.answer("❌ Укажите корректное число дней")
            return

    logger.debug(f"[AdminHandler]: Запрос подтверждения очистки — дней={days}")
    await message.answer(
        f"⚠️ Удалить замены старше {days} дней?",
        reply_markup=confirm_keyboard(f"clear_old_{days}", "cancel_clear_old"),
    )


@router.callback_query(F.data.startswith('clear_old_'))
async def cb_clear_old_confirm(callback: CallbackQuery):
    """
    Обрабатывает подтверждение очистки замен.

    :param callback: callback от кнопки подтверждения
    """
    days = int(callback.data.replace('clear_old_', ''))
    logger.info(f"[AdminHandler]: Подтверждена очистка замен — дней={days}, id={callback.from_user.id}")
    try:
        substitution_service.clear_old_substitutions(days_to_keep=days)
        await callback.answer()
        await callback.message.edit_text(f"✅ Замены старше {days} дней удалены")
    except Exception as e:
        logger.error(f"[AdminHandler]: Ошибка очистки замен — {e}")
        await callback.message.edit_text("❌ Ошибка при очистке замен")


@router.callback_query(F.data == 'cancel_clear_old')
async def cb_clear_old_cancel(callback: CallbackQuery):
    """Обрабатывает отмену очистки замен."""
    logger.info(f"[AdminHandler]: Очистка замен отменена — id={callback.from_user.id}")
    await callback.answer()
    await callback.message.edit_text("❌ Очистка отменена")


@router.message(Command('clear_all_substitutions'))
async def cmd_clear_all(message: Message):
    """
    Обрабатывает команду /clear_all_substitutions.
    Запрашивает подтверждение перед полным удалением всех данных замен.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[AdminHandler]: /clear_all_substitutions — пользователь id={user.id}")

    if not _is_admin(user.id):
        await message.answer("❌ У вас нет доступа")
        return

    await message.answer(
        "⚠️ <b>Удалить ВСЕ замены?</b> Это действие нельзя отменить.",
        reply_markup=confirm_keyboard("confirm_clear_all", "cancel_clear_all"),
    )


@router.callback_query(F.data == 'confirm_clear_all')
async def cb_clear_all_confirm(callback: CallbackQuery):
    """Обрабатывает подтверждение полного удаления всех замен."""
    logger.info(f"[AdminHandler]: Подтверждено удаление всех замен — id={callback.from_user.id}")
    try:
        ok = substitution_service.clear_all_substitutions_data()
        await callback.answer()
        await callback.message.edit_text("✅ Все замены удалены" if ok else "❌ Ошибка при удалении")
    except Exception as e:
        logger.error(f"[AdminHandler]: Ошибка полного удаления замен — {e}")
        await callback.message.edit_text("❌ Ошибка при удалении")


@router.callback_query(F.data == 'cancel_clear_all')
async def cb_clear_all_cancel(callback: CallbackQuery):
    """Обрабатывает отмену полного удаления замен."""
    logger.info(f"[AdminHandler]: Полное удаление замен отменено — id={callback.from_user.id}")
    await callback.answer()
    await callback.message.edit_text("❌ Удаление отменено")
