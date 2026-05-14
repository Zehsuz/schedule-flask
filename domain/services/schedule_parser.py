"""
Краткое описание: Сервис парсинга расписания из XLSX-файлов. Находит файл расписания
    по названию группы, определяет тип недели (жёлтая/зелёная) и возвращает список пар.
Автор: Захаров Захар
"""

import logging
import os
from typing import Dict, List, Optional

import pandas as pd

from data.config import config
from domain.utils.schedule_times import get_class_hour_subject, get_time_slots

logger = logging.getLogger(__name__)


class ScheduleParser:
    """
    Краткое описание: Парсер XLSX-файлов расписания. Отвечает за чтение файла группы,
        определение границ жёлтой и зелёной недель и извлечение данных о каждой паре.
    Автор: Захаров Захар
    """

    def __init__(self):
        """Инициализация — задаёт путь к папке с файлами групп и маппинг дней недели."""
        logger.info(f"[ScheduleParser]: Инициализация — каталог групп: {config.GROUPS_DIR}")

        self.groups_directory = config.GROUPS_DIR

        # Соответствие русских названий дней (как в XLSX) числовым значениям 1-7
        self.days_mapping = {
            'ПОНЕДЕЛЬНИК': 1, 'ВТОРНИК': 2, 'СРЕДА': 3,
            'ЧЕТВЕРГ': 4, 'ПЯТНИЦА': 5, 'СУББОТА': 6, 'ВОСКРЕСЕНЬЕ': 7,
        }

    def get_schedule_from_xlsx(self, group_name: str, day: int = None, week_type: str = None) -> List[Dict]:
        """
        Возвращает список пар для указанной группы из XLSX-файла.

        :param group_name: название группы (например, 'ВЕТ 22-01')
        :param day: день недели 1-7 (None — все дни)
        :param week_type: 'yellow' или 'green' (None — оба типа)
        :return: список словарей с полями lesson_number, start_time, end_time,
                 subject, teacher, classroom, week_type, day_of_week, subgroup
        """
        logger.info(f"[ScheduleParser]: Запрос расписания — группа={group_name}, день={day}, неделя={week_type}")
        try:
            result = self._parse_xlsx_schedule(group_name, day, week_type)
            logger.debug(f"[ScheduleParser]: Результат парсинга — найдено {len(result)} пар для группы {group_name}")
            return result
        except FileNotFoundError as e:
            logger.error(f"[ScheduleParser]: Ошибка — файл не найден: {e}")
            return []
        except Exception as e:
            logger.error(f"[ScheduleParser]: Ошибка парсинга для группы {group_name} — {e}")
            return []

    def _parse_xlsx_schedule(self, group_name: str, day: Optional[int], week_type: Optional[str]) -> List[Dict]:
        """
        Внутренний метод: читает XLSX и извлекает пары согласно фильтрам дня и типа недели.

        :param group_name: название группы
        :param day: фильтр дня (None — без фильтра)
        :param week_type: фильтр типа недели (None — без фильтра)
        :return: список пар
        """
        xlsx_file = self._find_schedule_file(group_name)
        df = pd.read_excel(xlsx_file, sheet_name=0, header=None)
        logger.debug(f"[ScheduleParser]: Файл загружен — {xlsx_file}, размер {df.shape}")

        week_ranges = self._detect_week_ranges(df)
        schedule = []

        for week_start, week_end, current_week_type in week_ranges:
            # Пропускаем блок, если тип недели не совпадает с запрошенным
            if week_type is not None and current_week_type != week_type:
                continue

            current_day_num = None

            for i in range(week_start, min(week_end + 1, len(df))):
                row = df.iloc[i]

                # Обнаружен заголовок дня недели — обновляем текущий день
                if pd.notna(row[0]) and row[0] in self.days_mapping:
                    current_day_num = self.days_mapping[row[0]]
                    # Бывает, что нулевая пара записана в той же строке, что и день
                    if self._is_lesson_row(row):
                        if day is None or current_day_num == day:
                            schedule.extend(self._parse_lesson_row(df, i, current_day_num, current_week_type))
                    continue

                # Если задан фильтр по дню — пропускаем строки других дней
                if day is not None and current_day_num != day:
                    continue

                if self._is_lesson_row(row):
                    schedule.extend(self._parse_lesson_row(df, i, current_day_num, current_week_type))

        return schedule

    def _find_schedule_file(self, group_name: str) -> str:
        """
        Ищет XLSX-файл расписания для указанной группы.

        :param group_name: название группы
        :return: путь к найденному файлу
        :raises FileNotFoundError: если файл не найден ни по одному из путей
        """
        file_name = group_name.replace(' ', '_') + '.xlsx'
        candidates = [
            os.path.join(self.groups_directory, file_name),
            os.path.join(self.groups_directory, group_name + '.xlsx'),
            file_name,
        ]
        for path in candidates:
            if os.path.exists(path):
                logger.debug(f"[ScheduleParser]: Файл найден — {path}")
                return path
        raise FileNotFoundError(
            f"Файл расписания для группы '{group_name}' не найден. Проверенные пути: {candidates}"
        )

    def _detect_week_ranges(self, df: pd.DataFrame) -> List[tuple]:
        """
        Определяет границы жёлтой и зелёной недель в файле по позиции строки 'ПОНЕДЕЛЬНИК'.

        :param df: DataFrame всего листа
        :return: список кортежей (start_row, end_row, week_type)
        :raises ValueError: если структура файла не распознана
        """
        # Ищем все строки с заголовком 'ПОНЕДЕЛЬНИК' — каждая означает начало новой недели
        monday_positions = [
            i for i, row in df.iterrows()
            if pd.notna(row[0]) and row[0] == 'ПОНЕДЕЛЬНИК'
        ]
        logger.debug(f"[ScheduleParser]: Позиции ПОНЕДЕЛЬНИК — {monday_positions}")

        if len(monday_positions) >= 2:
            # Два блока ПОНЕДЕЛЬНИК → жёлтая неделя первая, зелёная вторая
            return [
                (monday_positions[0], monday_positions[1] - 1, 'yellow'),
                (monday_positions[1], len(df) - 1, 'green'),
            ]
        elif monday_positions:
            return [(monday_positions[0], len(df) - 1, 'yellow')]
        else:
            raise ValueError("Не удалось найти структуру расписания в файле (отсутствует ПОНЕДЕЛЬНИК)")

    def _is_lesson_row(self, row: pd.Series) -> bool:
        """
        Проверяет, содержит ли строка данные о паре.

        :param row: строка DataFrame
        :return: True если строка — запись о паре
        """
        # Обычная пара: колонка 3 содержит временной диапазон вида '8.30-10.00'
        if pd.notna(row[3]) and isinstance(row[3], str) and '.' in str(row[3]) and '-' in str(row[3]):
            return True
        # Нулевая пара (классный час): номер пары 0 и есть название предмета
        if pd.notna(row[1]) and str(row[1]).strip() == '0' and pd.notna(row[4]):
            return True
        return False

    def _parse_lesson_row(self, df: pd.DataFrame, row_index: int, day_num: int, week_type: str) -> List[Dict]:
        """
        Извлекает данные о паре (или двух подгруппах) из строки DataFrame.

        :param df: полный DataFrame файла
        :param row_index: индекс обрабатываемой строки
        :param day_num: номер дня недели 1-7
        :param week_type: тип недели ('yellow' / 'green')
        :return: список словарей-пар (1 или 2 элемента при подгруппах)
        """
        row = df.iloc[row_index]
        lesson_number = int(row[1]) if pd.notna(row[1]) else None
        classroom = str(row[7]).strip() if pd.notna(row[7]) else ''

        # Время берём из нашей таблицы расписания, а не из файла
        start_time, end_time = get_time_slots(day_num, lesson_number)

        # Нулевая пара без явного времени — определяем название по дню
        subject_for_zero = None
        if lesson_number == 0 and not (pd.notna(row[3]) and str(row[3]).strip()):
            subject_for_zero = get_class_hour_subject(day_num)

        # Преподаватель записан в следующей строке файла
        teacher_row = df.iloc[row_index + 1] if row_index + 1 < len(df) else None
        subjects_data = self._extract_subjects(row, teacher_row)

        lessons = []
        for s in subjects_data:
            if s['subject'] and s['subject'] not in ['НЕТ', 'nan']:
                lessons.append({
                    'lesson_number': lesson_number,
                    'start_time': start_time,
                    'end_time': end_time,
                    'subject': subject_for_zero or s['subject'],
                    'teacher': s['teacher'],
                    'classroom': s['classroom'] or classroom,
                    'week_type': week_type,
                    'day_of_week': day_num,
                    'subgroup': s.get('subgroup', 0),
                })
        return lessons

    def _extract_subjects(self, lesson_row: pd.Series, teacher_row: Optional[pd.Series]) -> List[Dict]:
        """
        Извлекает предметы с учётом деления на подгруппы.
        Колонка 4 — предмет 1-й подгруппы, колонка 6 — предмет 2-й подгруппы.

        :param lesson_row: строка с номером пары и предметами
        :param teacher_row: следующая строка с фамилиями преподавателей
        :return: список словарей {subject, teacher, classroom, subgroup}
        """
        def fmt_classroom(v):
            """Приводит номер аудитории к строке, убирая лишнее '.0'."""
            if pd.isna(v):
                return ''
            s = str(v).strip()
            return s[:-2] if s.endswith('.0') else s

        subject1 = lesson_row[4] if pd.notna(lesson_row[4]) else None
        classroom1 = fmt_classroom(lesson_row[5])
        teacher1 = str(teacher_row[4]).strip() if teacher_row is not None and pd.notna(teacher_row[4]) else ''

        subject2 = lesson_row[6] if pd.notna(lesson_row[6]) else None
        classroom2 = fmt_classroom(lesson_row[7])
        teacher2 = str(teacher_row[6]).strip() if teacher_row is not None and pd.notna(teacher_row[6]) else ''

        has1 = subject1 and str(subject1).strip() not in ('', 'nan', 'НЕТ')
        has2 = subject2 and str(subject2).strip() not in ('', 'nan', 'НЕТ')

        result = []
        if has1:
            # subgroup=0 означает общий предмет для всей группы
            result.append({'subject': str(subject1).strip(), 'teacher': teacher1,
                           'classroom': classroom1, 'subgroup': 1 if has2 else 0})
        if has2:
            result.append({'subject': str(subject2).strip(), 'teacher': teacher2,
                           'classroom': classroom2, 'subgroup': 2})

        # Если аудитория не найдена в колонке подгруппы — берём из общей колонки
        if len(result) == 1 and not result[0]['classroom']:
            result[0]['classroom'] = fmt_classroom(lesson_row[7])

        return result or [{'subject': '', 'teacher': '', 'classroom': '', 'subgroup': 0}]

    def get_available_groups(self) -> List[str]:
        """
        Возвращает список названий групп, для которых есть XLSX-файл.

        :return: список строк вида 'ВЕТ 22-01'
        """
        if not os.path.exists(self.groups_directory):
            logger.warning(f"[ScheduleParser]: Каталог групп не найден — {self.groups_directory}")
            return []
        groups = [
            f.replace('.xlsx', '').replace('_', ' ')
            for f in os.listdir(self.groups_directory)
            if f.endswith('.xlsx')
        ]
        logger.debug(f"[ScheduleParser]: Доступные группы — {len(groups)} шт.")
        return groups
