"""
Краткое описание: Модуль Reply-клавиатур. Содержит функции для создания постоянных
    клавиатур нижней панели, доступных пользователю в любой момент диалога.
Автор: Захаров Захар
"""

import logging

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

logger = logging.getLogger(__name__)


def main_keyboard() -> ReplyKeyboardMarkup:
    """
    Создаёт и возвращает главную Reply-клавиатуру с основными разделами бота.

    :return: ReplyKeyboardMarkup с кнопками расписания, профиля и настроек
    """
    logger.debug("[ReplyKeyboards]: Создание главной клавиатуры")
    return ReplyKeyboardMarkup(
        keyboard=[
            # Первый ряд — просмотр расписания
            [KeyboardButton(text='📅 Сегодня'), KeyboardButton(text='📆 Завтра')],
            # Второй ряд — неделя и профиль
            [KeyboardButton(text='📋 Неделя'), KeyboardButton(text='👤 Профиль')],
            # Третий ряд — настройки
            [KeyboardButton(text='⚙️ Настройки')],
        ],
        resize_keyboard=True,
        input_field_placeholder='Выберите действие...',
    )
