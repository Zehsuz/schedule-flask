"""
Краткое описание: Модуль Inline-клавиатур. Содержит функции для создания встроенных
    клавиатур под сообщениями: выбор группы и кнопки подтверждения действий.
Автор: Захаров Захар
"""

import logging

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

logger = logging.getLogger(__name__)


def groups_keyboard(groups: list) -> InlineKeyboardMarkup:
    """
    Создаёт inline-клавиатуру с кнопкой для каждой учебной группы.
    Группы сортируются по названию, кнопки выстраиваются по 2 в ряд.

    :param groups: список словарей с полями 'id' и 'name'
    :return: InlineKeyboardMarkup с кнопками групп
    """
    logger.debug(f"[InlineKeyboards]: Создание клавиатуры групп — кол-во={len(groups)}")
    builder = InlineKeyboardBuilder()

    # Сортируем группы по имени для удобства поиска
    for group in sorted(groups, key=lambda x: x['name']):
        # callback_data содержит id группы для последующей обработки
        builder.button(text=group['name'], callback_data=f"group_{group['id']}")

    # Раскладываем кнопки по 2 в ряд
    builder.adjust(2)
    return builder.as_markup()


def confirm_keyboard(confirm_data: str, cancel_data: str) -> InlineKeyboardMarkup:
    """
    Создаёт универсальную клавиатуру подтверждения с кнопками «Да» и «Отмена».

    :param confirm_data: callback_data для кнопки подтверждения
    :param cancel_data: callback_data для кнопки отмены
    :return: InlineKeyboardMarkup с двумя кнопками
    """
    logger.debug(f"[InlineKeyboards]: Создание клавиатуры подтверждения — confirm={confirm_data}")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='✅ Да', callback_data=confirm_data)],
        [InlineKeyboardButton(text='❌ Отмена', callback_data=cancel_data)],
    ])
