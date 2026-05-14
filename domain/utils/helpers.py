"""
Краткое описание: Вспомогательные утилиты для работы с датами и типом недели.
    Определяет жёлтую/зелёную неделю относительно 1 сентября учебного года.
Автор: Захаров Захар
"""

import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def get_day_name(day_number: int) -> str:
    """
    Возвращает русское название дня недели по его номеру.

    :param day_number: номер дня 0-6 (0 — понедельник)
    :return: строка с названием дня
    """
    days = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
    return days[day_number] if 0 <= day_number < 7 else "Неизвестный день"


def get_week_type(date: datetime = None) -> str:
    """
    Определяет тип недели (жёлтая или зелёная) для указанной даты.
    Отсчёт ведётся от 1 сентября: первая неделя — жёлтая (нечётная),
    вторая — зелёная (чётная) и так далее.

    :param date: дата для проверки (None — текущий момент)
    :return: 'yellow' или 'green'
    """
    if date is None:
        date = datetime.now()

    # Определяем точку отсчёта: 1 сентября текущего или прошлого учебного года
    september_1 = datetime(date.year, 9, 1)
    if date.month < 9:
        # Если месяц до сентября — берём прошлый год
        september_1 = datetime(date.year - 1, 9, 1)

    # Вычисляем порядковый номер недели от начала учебного года
    days_diff = (date - september_1).days
    week_number = days_diff // 7 + 1

    # Нечётные недели — жёлтые, чётные — зелёные
    week_type = 'yellow' if week_number % 2 == 1 else 'green'
    logger.debug(f"[Helpers]: Тип недели — дата={date.date()}, неделя №{week_number}, тип={week_type}")
    return week_type


def get_week_color(week_type: str) -> str:
    """
    Возвращает эмодзи-цвет для указанного типа недели.

    :param week_type: 'yellow' или 'green'
    :return: '🟡' или '🟢'
    """
    return '🟡' if week_type == 'yellow' else '🟢'


def get_week_display_name(week_type: str) -> str:
    """
    Возвращает русское название типа недели для отображения пользователю.

    :param week_type: 'yellow' или 'green'
    :return: 'желтая' или 'зеленая'
    """
    return 'желтая' if week_type == 'yellow' else 'зеленая'
