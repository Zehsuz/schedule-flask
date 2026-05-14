"""
Краткое описание: Сервис получения расписания. Объединяет парсинг XLSX-файлов и применение
    замен для формирования итогового расписания на сегодня, завтра или всю неделю.
Автор: Захаров Захар
"""

import logging
from datetime import datetime, timedelta

from domain.services.schedule_parser import ScheduleParser
from domain.services.substitution_service import SubstitutionService
from domain.utils.helpers import get_week_type

logger = logging.getLogger(__name__)


class ScheduleService:
    """
    Краткое описание: Класс бизнес-логики расписания. Предоставляет методы для получения
        расписания на конкретный день или всю неделю с учётом замен и типа недели.
    Автор: Захаров Захар
    """

    def __init__(self):
        """Инициализация — создаёт экземпляры парсера и сервиса замен."""
        logger.info("[ScheduleService]: Инициализация")
        self.parser = ScheduleParser()
        self.substitution_service = SubstitutionService()

    def get_week_type(self, date: datetime = None) -> str:
        """
        Определяет тип текущей (или указанной) недели.

        :param date: дата для проверки (None — текущая дата)
        :return: 'yellow' или 'green'
        """
        return get_week_type(date)

    def get_today_schedule(self, group_name: str) -> list:
        """
        Возвращает расписание на сегодня с учётом замен, отсортированное по номеру пары.

        :param group_name: название учебной группы
        :return: список словарей-пар
        """
        logger.info(f"[ScheduleService]: Запрос расписания на сегодня — группа={group_name}")
        try:
            today = datetime.now().weekday() + 1
            week_type = self.get_week_type()
            today_date = datetime.now().strftime('%Y-%m-%d')

            schedule = self.parser.get_schedule_from_xlsx(group_name, today, week_type)
            logger.debug(f"[ScheduleService]: Из XLSX получено {len(schedule)} пар на сегодня")

            schedule = self.substitution_service.apply_substitutions_to_schedule(schedule, group_name, today_date)

            result = sorted(schedule, key=lambda x: (x.get('lesson_number', 0), x.get('subgroup', 0)))
            logger.debug(f"[ScheduleService]: После замен и сортировки — {len(result)} пар")
            return result
        except Exception as e:
            logger.error(f"[ScheduleService]: Ошибка получения расписания на сегодня для {group_name} — {e}")
            return []

    def get_tomorrow_schedule(self, group_name: str) -> list:
        """
        Возвращает расписание на завтра с учётом замен.

        :param group_name: название учебной группы
        :return: список словарей-пар
        """
        logger.info(f"[ScheduleService]: Запрос расписания на завтра — группа={group_name}")
        try:
            tomorrow_date = datetime.now() + timedelta(days=1)
            tomorrow = tomorrow_date.weekday() + 1
            week_type = self.get_week_type(tomorrow_date)
            tomorrow_date_str = tomorrow_date.strftime('%Y-%m-%d')

            schedule = self.parser.get_schedule_from_xlsx(group_name, tomorrow, week_type)
            logger.debug(f"[ScheduleService]: Из XLSX получено {len(schedule)} пар на завтра")

            schedule = self.substitution_service.apply_substitutions_to_schedule(schedule, group_name, tomorrow_date_str)

            result = sorted(schedule, key=lambda x: (x.get('lesson_number', 0), x.get('subgroup', 0)))
            logger.debug(f"[ScheduleService]: После замен и сортировки — {len(result)} пар на завтра")
            return result
        except Exception as e:
            logger.error(f"[ScheduleService]: Ошибка получения расписания на завтра для {group_name} — {e}")
            return []

    def get_week_schedule(self, group_name: str) -> list:
        """
        Возвращает расписание на всю текущую неделю с учётом замен для каждого дня.

        :param group_name: название учебной группы
        :return: список словарей-пар (все дни объединены в один список)
        """
        logger.info(f"[ScheduleService]: Запрос расписания на неделю — группа={group_name}")
        try:
            week_type = self.get_week_type()
            schedule = self.parser.get_schedule_from_xlsx(group_name, week_type=week_type)
            logger.debug(f"[ScheduleService]: Из XLSX получено {len(schedule)} пар на неделю")

            result = []
            # Применяем замены отдельно для каждого дня, чтобы подставить правильную дату
            for day in range(1, 8):
                day_schedule = [l for l in schedule if l.get('day_of_week') == day]
                day_date = self._date_for_weekday(day)
                result.extend(
                    self.substitution_service.apply_substitutions_to_schedule(day_schedule, group_name, day_date)
                )

            logger.debug(f"[ScheduleService]: Итоговое расписание на неделю — {len(result)} пар")
            return result
        except Exception as e:
            logger.error(f"[ScheduleService]: Ошибка получения недельного расписания для {group_name} — {e}")
            return []

    def _date_for_weekday(self, target_weekday: int) -> str:
        """
        Вычисляет дату для нужного дня текущей недели.

        :param target_weekday: день недели 1-7 (1 — понедельник)
        :return: дата в формате 'YYYY-MM-DD'
        """
        today_weekday = datetime.now().weekday() + 1
        target_date = datetime.now() + timedelta(days=target_weekday - today_weekday)
        return target_date.strftime('%Y-%m-%d')

    def get_available_groups(self) -> list:
        """
        Возвращает список групп, доступных в каталоге XLSX-файлов.

        :return: список строк — названий групп
        """
        return self.parser.get_available_groups()
