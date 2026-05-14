"""
Краткое описание: Обработчики команд расписания. Отвечает за отображение расписания
    на сегодня, завтра и всю неделю, а также за выбор группы и просмотр профиля.
Автор: Захаров Захар
"""

import logging
from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from data.database.database import Database
from keyboards.inline import groups_keyboard
from keyboards.reply import main_keyboard
from domain.services.schedule_service import ScheduleService
from domain.utils.helpers import get_week_color, get_week_display_name

logger = logging.getLogger(__name__)
router = Router()
db = Database()
schedule_service = ScheduleService()

# Названия дней недели для отображения (индекс 0 = понедельник)
DAYS = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]


def _get_user_group(user_id: int):
    """
    Загружает данные пользователя вместе с названием выбранной группы.

    :param user_id: Telegram ID пользователя
    :return: sqlite3.Row с полями пользователя и group_name, или None
    """
    cursor = db.get_cursor()
    cursor.execute(
        'SELECT u.*, g.name as group_name FROM users u '
        'LEFT JOIN groups g ON u.group_id = g.id WHERE u.telegram_id = ?',
        (user_id,),
    )
    return cursor.fetchone()


def _format_lessons(schedule: list, group_name: str, day_num: int, week_type: str) -> str:
    """
    Форматирует расписание одного дня в читаемый HTML-текст для Telegram.

    :param schedule: список пар (словари)
    :param group_name: название группы
    :param day_num: номер дня 1-7
    :param week_type: тип недели 'yellow'/'green'
    :return: отформатированная строка с HTML-разметкой
    """
    week_color = get_week_color(week_type)
    week_name = get_week_display_name(week_type)
    day_name = DAYS[day_num - 1]

    has_subs = any(l.get('has_substitution') for l in schedule)
    sub_note = ' 🔄' if has_subs else ''

    text = (
        f"📅 <b>Расписание для группы {group_name}</b>\n"
        f"📋 <i>{day_name} ({week_color} {week_name} неделя{sub_note})</i>\n\n"
    )

    by_number: dict = {}
    for lesson in schedule:
        n = lesson['lesson_number']
        by_number.setdefault(n, []).append(lesson)

    for n in sorted(by_number):
        for lesson in sorted(by_number[n], key=lambda x: x.get('subgroup', 0)):
            subgroup_text = f" (п/г {lesson['subgroup']})" if lesson.get('subgroup', 0) > 0 else ''

            marker = ''
            if lesson.get('has_substitution'):
                marker = ' 🆕' if lesson.get('is_new_from_substitution') else ' 🔄'

            text += f"<b>{n} пара{marker}</b> 🕒 {lesson['start_time']}-{lesson['end_time']}\n"
            text += f"📚 {lesson['subject']}{subgroup_text}\n"
            if lesson.get('teacher') and lesson['teacher'] != '-':
                text += f"👨‍🏫 {lesson['teacher']}\n"
            if lesson.get('classroom') and lesson['classroom'] != '-':
                text += f"🚪 Аудитория: {lesson['classroom']}\n"
            text += "───────────────\n"

    return text


def _format_week(schedule: list, group_name: str, week_type: str) -> str:
    """
    Форматирует расписание на всю неделю в читаемый HTML-текст.

    :param schedule: список всех пар недели
    :param group_name: название группы
    :param week_type: тип недели 'yellow'/'green'
    :return: отформатированная строка с HTML-разметкой
    """
    week_color = get_week_color(week_type)
    week_name = get_week_display_name(week_type)
    text = (
        f"📅 <b>Расписание для группы {group_name}</b>\n"
        f"🗓️ <i>Вся неделя ({week_color} {week_name} неделя)</i>\n\n"
    )

    by_day: dict = {d: [] for d in range(1, 8)}
    for lesson in schedule:
        by_day[lesson.get('day_of_week', 0)].append(lesson)

    for day_num in range(1, 8):
        lessons = by_day[day_num]
        if not lessons:
            continue

        text += f"<b>📋 {DAYS[day_num - 1]}</b>\n"
        by_number: dict = {}
        for lesson in lessons:
            n = lesson['lesson_number']
            by_number.setdefault(n, []).append(lesson)

        for n in sorted(by_number):
            for lesson in sorted(by_number[n], key=lambda x: x.get('subgroup', 0)):
                subgroup_text = f" (п/г {lesson['subgroup']})" if lesson.get('subgroup', 0) > 0 else ''
                marker = ''
                if lesson.get('has_substitution'):
                    marker = ' 🆕' if lesson.get('is_new_from_substitution') else ' 🔄'

                text += f"  {n} пара{marker} 🕒 {lesson['start_time']}-{lesson['end_time']}\n"
                text += f"  📚 {lesson['subject']}{subgroup_text}\n"
                if lesson.get('teacher') and lesson['teacher'] != '-':
                    text += f"  👨‍🏫 {lesson['teacher']}\n"
                if lesson.get('classroom') and lesson['classroom'] != '-':
                    text += f"  🚪 {lesson['classroom']}\n"
                text += "  ───────\n"
        text += "\n"

    return text


@router.message(Command('today'))
@router.message(F.text == '📅 Сегодня')
async def cmd_today(message: Message):
    """
    Обрабатывает команду /today и нажатие кнопки «📅 Сегодня».
    Показывает расписание на текущий день с учётом замен.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[ScheduleHandler]: /today — пользователь id={user.id}")

    try:
        db_user = _get_user_group(user.id)
        if not db_user or not db_user['group_id']:
            logger.debug(f"[ScheduleHandler]: Группа не выбрана — id={user.id}")
            await message.answer("❌ Сначала выберите группу: /setgroup", reply_markup=main_keyboard())
            return

        week_type = schedule_service.get_week_type()
        schedule = schedule_service.get_today_schedule(db_user['group_name'])
        day_num = datetime.now().weekday() + 1

        if not schedule:
            await message.answer(
                f"📭 На сегодня пар нет! ({get_week_color(week_type)} {get_week_display_name(week_type)} неделя)",
                reply_markup=main_keyboard(),
            )
            logger.debug(f"[ScheduleHandler]: Пар на сегодня нет — группа={db_user['group_name']}")
            return

        await message.answer(
            _format_lessons(schedule, db_user['group_name'], day_num, week_type),
            reply_markup=main_keyboard(),
        )
        logger.debug(f"[ScheduleHandler]: Расписание на сегодня отправлено — группа={db_user['group_name']}, пар={len(schedule)}")

    except Exception as e:
        logger.error(f"[ScheduleHandler]: Ошибка /today для id={user.id} — {e}")
        await message.answer("❌ Ошибка при получении расписания")


@router.message(Command('tomorrow'))
@router.message(F.text == '📆 Завтра')
async def cmd_tomorrow(message: Message):
    """
    Обрабатывает команду /tomorrow и нажатие кнопки «📆 Завтра».
    Показывает расписание на следующий день.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[ScheduleHandler]: /tomorrow — пользователь id={user.id}")

    try:
        db_user = _get_user_group(user.id)
        if not db_user or not db_user['group_id']:
            await message.answer("❌ Сначала выберите группу: /setgroup", reply_markup=main_keyboard())
            return

        tomorrow_date = datetime.now() + timedelta(days=1)
        tomorrow_num = tomorrow_date.weekday() + 1
        week_type = schedule_service.get_week_type(tomorrow_date)
        schedule = schedule_service.get_tomorrow_schedule(db_user['group_name'])

        if not schedule:
            await message.answer(
                f"📭 На завтра ({DAYS[tomorrow_num - 1]}) пар нет! "
                f"({get_week_color(week_type)} {get_week_display_name(week_type)} неделя)",
                reply_markup=main_keyboard(),
            )
            return

        await message.answer(
            _format_lessons(schedule, db_user['group_name'], tomorrow_num, week_type),
            reply_markup=main_keyboard(),
        )
        logger.debug(f"[ScheduleHandler]: Расписание на завтра отправлено — группа={db_user['group_name']}, пар={len(schedule)}")

    except Exception as e:
        logger.error(f"[ScheduleHandler]: Ошибка /tomorrow для id={user.id} — {e}")
        await message.answer("❌ Ошибка при получении расписания на завтра")


@router.message(Command('week'))
@router.message(F.text == '📋 Неделя')
async def cmd_week(message: Message):
    """
    Обрабатывает команду /week и нажатие кнопки «📋 Неделя».
    Показывает расписание на всю текущую неделю.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[ScheduleHandler]: /week — пользователь id={user.id}")

    try:
        db_user = _get_user_group(user.id)
        if not db_user or not db_user['group_id']:
            await message.answer("❌ Сначала выберите группу: /setgroup", reply_markup=main_keyboard())
            return

        week_type = schedule_service.get_week_type()
        schedule = schedule_service.get_week_schedule(db_user['group_name'])

        if not schedule:
            await message.answer(
                f"📭 На неделю пар нет! ({get_week_color(week_type)} {get_week_display_name(week_type)} неделя)",
                reply_markup=main_keyboard(),
            )
            return

        text = _format_week(schedule, db_user['group_name'], week_type)

        # Telegram ограничивает одно сообщение 4096 символами — разбиваем при необходимости
        if len(text) > 4096:
            for i in range(0, len(text), 4096):
                await message.answer(text[i:i + 4096])
        else:
            await message.answer(text, reply_markup=main_keyboard())

        logger.debug(f"[ScheduleHandler]: Расписание на неделю отправлено — группа={db_user['group_name']}, пар={len(schedule)}")

    except Exception as e:
        logger.error(f"[ScheduleHandler]: Ошибка /week для id={user.id} — {e}")
        await message.answer("❌ Ошибка при получении расписания на неделю")


@router.message(Command('setgroup'))
async def cmd_setgroup(message: Message):
    """
    Обрабатывает команду /setgroup.
    Загружает список групп из БД и показывает inline-клавиатуру для выбора.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[ScheduleHandler]: /setgroup — пользователь id={user.id}")

    try:
        all_groups = db.get_all_groups()
        if not all_groups:
            logger.error(f"[ScheduleHandler]: Ошибка — группы не найдены в БД")
            await message.answer("❌ Группы не найдены. Обратитесь к администратору.")
            return

        groups = [{'id': g['id'], 'name': g['name']} for g in all_groups]
        logger.debug(f"[ScheduleHandler]: Клавиатура групп сформирована — {len(groups)} групп")
        await message.answer("🎓 Выберите вашу группу:", reply_markup=groups_keyboard(groups))

    except Exception as e:
        logger.error(f"[ScheduleHandler]: Ошибка /setgroup для id={user.id} — {e}")
        await message.answer("❌ Ошибка при загрузке групп")


@router.callback_query(F.data.startswith('group_'))
async def cb_group_select(callback: CallbackQuery):
    """
    Обрабатывает нажатие на кнопку с группой в inline-клавиатуре.
    Сохраняет выбранную группу в БД и подтверждает выбор пользователю.

    :param callback: входящий callback от inline-кнопки
    """
    group_id = callback.data.replace('group_', '')
    user = callback.from_user
    logger.info(f"[ScheduleHandler]: Выбор группы — id={user.id}, group_id={group_id}")

    try:
        cursor = db.get_cursor()
        cursor.execute('SELECT name FROM groups WHERE id = ?', (group_id,))
        group = cursor.fetchone()

        if not group:
            logger.error(f"[ScheduleHandler]: Ошибка — группа id={group_id} не найдена в БД")
            await callback.answer("❌ Группа не найдена")
            return

        now = datetime.now().isoformat()
        # Создаём запись пользователя если он ещё не зарегистрирован (пропустил /start)
        cursor.execute(
            'INSERT OR IGNORE INTO users (telegram_id, username, first_name, last_name, '
            'moderation_level, created_at, updated_at) VALUES (?, ?, ?, ?, 0, ?, ?)',
            (user.id, user.username, user.first_name, user.last_name, now, now),
        )
        cursor.execute(
            'UPDATE users SET group_id = ?, updated_at = ? WHERE telegram_id = ?',
            (group_id, now, user.id),
        )
        db.commit()

        logger.info(f"[ScheduleHandler]: Группа сохранена — id={user.id}, группа={group['name']}")
        await callback.answer(f"✅ Группа {group['name']} выбрана!")
        await callback.message.edit_text(
            f"🎓 <b>Группа {group['name']} выбрана!</b>\n\n"
            f"Смотрите расписание кнопкой «📅 Сегодня» или командой /today.\n"
            f"Для смены группы используйте /setgroup"
        )

    except Exception as e:
        logger.error(f"[ScheduleHandler]: Ошибка выбора группы для id={user.id} — {e}")
        await callback.answer("❌ Ошибка при сохранении группы")


@router.message(Command('profile'))
@router.message(F.text == '👤 Профиль')
async def cmd_profile(message: Message):
    """
    Обрабатывает команду /profile и нажатие кнопки «👤 Профиль».
    Показывает ID пользователя, имя, username и выбранную группу.

    :param message: входящее сообщение
    """
    user = message.from_user
    logger.info(f"[ScheduleHandler]: /profile — пользователь id={user.id}")

    try:
        db_user = _get_user_group(user.id)

        if not db_user or not db_user['group_name']:
            text = (
                f"👤 <b>Ваш профиль</b>\n\n"
                f"🆔 ID: {user.id}\n"
                f"👤 Имя: {user.first_name or 'Не указано'}\n"
                f"📛 Username: @{user.username or 'не указан'}\n"
                f"🎓 Группа: <b>Не выбрана</b>\n\n"
                f"Используйте /setgroup чтобы выбрать группу"
            )
        else:
            text = (
                f"👤 <b>Ваш профиль</b>\n\n"
                f"🆔 ID: {user.id}\n"
                f"👤 Имя: {user.first_name or 'Не указано'}\n"
                f"📛 Username: @{user.username or 'не указан'}\n"
                f"🎓 Группа: <b>{db_user['group_name']}</b>\n"
                f"📅 Зарегистрирован: {db_user['created_at'][:10]}"
            )

        await message.answer(text)
        logger.debug(f"[ScheduleHandler]: Профиль отправлен — id={user.id}, группа={db_user['group_name'] if db_user else 'нет'}")

    except Exception as e:
        logger.error(f"[ScheduleHandler]: Ошибка /profile для id={user.id} — {e}")
        await message.answer("❌ Ошибка при получении профиля")


@router.message(F.text == '⚙️ Настройки')
async def cmd_settings(message: Message):
    """
    Обрабатывает нажатие кнопки «⚙️ Настройки».
    Показывает краткое меню настроек.

    :param message: входящее сообщение
    """
    logger.info(f"[ScheduleHandler]: Настройки — пользователь id={message.from_user.id}")
    await message.answer(
        "⚙️ <b>Настройки</b>\n\n"
        "/setgroup — сменить группу\n"
        "/profile — ваш профиль"
    )
