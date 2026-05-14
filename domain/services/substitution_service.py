"""
Краткое описание: Сервис работы с заменами расписания. Парсит XLSX-файлы замен,
    сохраняет данные в JSON по датам и применяет замены к базовому расписанию.
Автор: Захаров Захар
"""

import json
import logging
import os
import re
import shutil
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import pandas as pd

from data.config import config
from domain.utils.schedule_times import get_time_slots

logger = logging.getLogger(__name__)


class SubstitutionService:
    """
    Краткое описание: Класс управления заменами расписания. Отвечает за парсинг
        XLSX-файла замен, хранение данных в файловой системе (JSON по датам)
        и применение замен к списку пар при отображении расписания.
    Автор: Захаров Захар
    """

    def __init__(self):
        """Инициализация — задаёт пути к папкам замен и создаёт их при отсутствии."""
        logger.info("[SubstitutionService]: Инициализация")
        self.substitutions_dir = config.SUBSTITUTIONS_DIR
        self.active_dir = os.path.join(self.substitutions_dir, 'active')
        os.makedirs(self.substitutions_dir, exist_ok=True)
        os.makedirs(self.active_dir, exist_ok=True)

        # Маппинг колонок XLSX-файла замен
        self.column_mapping = {
            'group': 0, 'lesson_number': 1,
            'removed_subgroup': 2, 'removed_subject': 3, 'removed_teacher': 4, 'removed_classroom': 5,
            'added_subgroup': 6, 'added_subject': 7, 'added_teacher': 8, 'added_classroom': 9,
        }

    # ── ПАРСИНГ XLSX ─────────────────────────────────────────────────────────

    def parse_and_save_substitutions(self, file_path: str) -> bool:
        """
        Парсит XLSX-файл замен и сохраняет данные в файловую систему.

        :param file_path: путь к файлу замен (.xlsx)
        :return: True при успехе, False при ошибке
        """
        logger.info(f"[SubstitutionService]: Загрузка замен — файл={file_path}")
        try:
            grouped = self._parse_file(file_path)
            if not grouped:
                logger.error(f"[SubstitutionService]: Ошибка — файл не содержит данных: {file_path}")
                return False
            self.save_substitutions(grouped, grouped[0]['date'])
            logger.info(f"[SubstitutionService]: Замены сохранены — {len(grouped)} групп, дата={grouped[0]['date']}")
            return True
        except Exception as e:
            logger.error(f"[SubstitutionService]: Ошибка загрузки файла замен — {e}")
            return False

    def _parse_file(self, file_path: str) -> List[Dict]:
        """
        Читает XLSX и возвращает сгруппированные по учебным группам данные о заменах.

        :param file_path: путь к файлу
        :return: список словарей {group_name, date, substitutions:[...]}
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(file_path)

        # with-блок гарантирует закрытие файлового дескриптора на Windows,
        # иначе os.remove() в finally вызывающего кода получит PermissionError
        with pd.ExcelFile(file_path) as excel_file:
            # Дата замен берётся из названия первого листа (например, '15.01')
            date_str = self._extract_date(excel_file.sheet_names[0])
            logger.debug(f"[SubstitutionService]: Дата из листа '{excel_file.sheet_names[0]}' → {date_str}")
            df = pd.read_excel(excel_file, sheet_name=0, header=None)

        data_start = self._find_data_start(df)
        data_df = df.iloc[data_start:].dropna(how='all')

        rows = self._parse_rows(data_df, date_str)
        return self._group_by_group(rows)

    def _extract_date(self, sheet_name: str) -> str:
        """
        Извлекает дату из названия листа Excel.

        :param sheet_name: название листа (например, '15.01' или '15.01.2025')
        :return: дата в формате 'YYYY-MM-DD'
        """
        m = re.search(r'(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?', sheet_name)
        if m:
            day, month, year = m.groups()
            year = int(year) if year else datetime.now().year
            return f"{year}-{day.zfill(2)}-{month.zfill(2)}"
        fallback = datetime.now().strftime('%Y-%m-%d')
        logger.warning(f"[SubstitutionService]: Дата не распознана в названии листа '{sheet_name}' — используем {fallback}")
        return fallback

    def _find_data_start(self, df: pd.DataFrame) -> int:
        """
        Ищет строку начала данных (строку после заголовка 'Группа').

        :param df: DataFrame всего листа
        :return: индекс первой строки с данными
        """
        for i, row in df.iterrows():
            if pd.notna(row[0]) and 'Группа' in str(row[0]):
                return i + 2
        logger.warning("[SubstitutionService]: Заголовок 'Группа' не найден — начинаем с строки 5")
        return 5

    def _parse_rows(self, data_df: pd.DataFrame, date_str: str) -> List[Dict]:
        """
        Разбирает строки данных о заменах построчно.

        :param data_df: DataFrame только с данными (без заголовков)
        :param date_str: дата замен в формате 'YYYY-MM-DD'
        :return: список плоских словарей с данными о каждой замене
        """
        result = []
        current_group = None

        for _, row in data_df.iterrows():
            try:
                if pd.notna(row[self.column_mapping['group']]):
                    current_group = str(row[self.column_mapping['group']]).strip()

                if not current_group or pd.isna(row[self.column_mapping['lesson_number']]):
                    continue

                lesson_number = self._validate_lesson_number(row[self.column_mapping['lesson_number']])
                if lesson_number is None:
                    continue

                removed = self._parse_lesson_info(row, 'removed') or {
                    'subgroup': 0, 'subject': '-', 'teacher': '-', 'classroom': '-'
                }
                added = self._parse_lesson_info(row, 'added') or {
                    'subgroup': 0, 'subject': '-', 'teacher': '-', 'classroom': '-'
                }

                if removed['subject'] == '-' and added['subject'] == '-':
                    continue

                result.append({
                    'group_name': current_group,
                    'date': date_str,
                    'lesson_number': lesson_number,
                    'removed_lesson': removed,
                    'added_lesson': added,
                })
            except Exception as e:
                logger.error(f"[SubstitutionService]: Ошибка обработки строки — {e}")
        return result

    def _validate_lesson_number(self, value: Any) -> Optional[int]:
        """
        Валидирует номер пары: допустимы значения 0-7.

        :param value: исходное значение из ячейки
        :return: целое число 0-7 или None при невалидном значении
        """
        try:
            n = int(float(value))
            return n if 0 <= n <= 7 else None
        except (ValueError, TypeError):
            return None

    def _parse_lesson_info(self, row: pd.Series, lesson_type: str) -> Optional[Dict]:
        """
        Извлекает данные о снятом или назначенном занятии из строки.

        :param row: строка DataFrame
        :param lesson_type: 'removed' или 'added'
        :return: словарь {subgroup, subject, teacher, classroom} или None если пусто
        """
        p = f'{lesson_type}_'
        vals = [
            row[self.column_mapping[f'{p}subgroup']],
            row[self.column_mapping[f'{p}subject']],
            row[self.column_mapping[f'{p}teacher']],
            row[self.column_mapping[f'{p}classroom']],
        ]
        if not any(pd.notna(v) for v in vals):
            return None

        def clean(v):
            """Приводит значение ячейки к строке, убирая '.0' из чисел."""
            if pd.isna(v):
                return '-'
            s = str(v).strip()
            return s[:-2] if s.endswith('.0') else s

        subgroup = 0
        try:
            sg = str(row[self.column_mapping[f'{p}subgroup']]).strip()
            subgroup = int(sg) if sg in ('1', '2') else 0
        except Exception:
            pass

        return {
            'subgroup': subgroup,
            'subject': clean(row[self.column_mapping[f'{p}subject']]),
            'teacher': clean(row[self.column_mapping[f'{p}teacher']]),
            'classroom': clean(row[self.column_mapping[f'{p}classroom']]),
        }

    def _group_by_group(self, rows: List[Dict]) -> List[Dict]:
        """
        Группирует плоский список замен по учебным группам.

        :param rows: плоский список замен от _parse_rows
        :return: список словарей {group_name, date, substitutions:[...]}
        """
        groups: Dict[str, Dict] = {}
        for row in rows:
            key = f"{row['group_name']}_{row['date']}"
            if key not in groups:
                groups[key] = {'group_name': row['group_name'], 'date': row['date'], 'substitutions': []}
            groups[key]['substitutions'].append({
                'lesson_number': row['lesson_number'],
                'removed_lesson': row['removed_lesson'],
                'added_lesson': row['added_lesson'],
            })
        return sorted(groups.values(), key=lambda x: x['group_name'])

    # ── ХРАНЕНИЕ ─────────────────────────────────────────────────────────────

    def save_substitutions(self, data: List[Dict], date: str = None):
        """
        Сохраняет замены в JSON-файлы: по одному файлу на каждую группу в папке с датой.
        Если дата совпадает с сегодняшней — дополнительно копирует в папку active/.

        :param data: список сгруппированных замен
        :param date: дата сохранения 'YYYY-MM-DD' (None — из первого элемента данных)
        """
        if not data:
            return
        save_date = date or data[0].get('date') or datetime.now().strftime('%Y-%m-%d')
        date_dir = os.path.join(self.substitutions_dir, save_date)
        os.makedirs(date_dir, exist_ok=True)

        logger.info(f"[SubstitutionService]: Сохранение замен — дата={save_date}, групп={len(data)}")
        for group_data in data:
            group_data['date'] = save_date
            filename = f"{group_data['group_name'].replace(' ', '_')}.json"
            path = os.path.join(date_dir, filename)
            try:
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(group_data, f, ensure_ascii=False, indent=2)
                logger.debug(f"[SubstitutionService]: Сохранено — {path}")
            except Exception as e:
                logger.error(f"[SubstitutionService]: Ошибка сохранения {path} — {e}")

        # Дублируем в active/ если замены на сегодня
        if save_date == datetime.now().strftime('%Y-%m-%d'):
            for group_data in data:
                filename = f"{group_data['group_name'].replace(' ', '_')}.json"
                active_path = os.path.join(self.active_dir, filename)
                try:
                    with open(active_path, 'w', encoding='utf-8') as f:
                        json.dump(group_data, f, ensure_ascii=False, indent=2)
                    logger.debug(f"[SubstitutionService]: Скопировано в active — {active_path}")
                except Exception as e:
                    logger.error(f"[SubstitutionService]: Ошибка копирования в active — {e}")

    def get_substitutions_for_group(self, group_name: str, date: str = None) -> Optional[Dict]:
        """
        Загружает замены для группы на указанную дату.

        :param group_name: название группы
        :param date: дата 'YYYY-MM-DD' (None — сегодня)
        :return: словарь с заменами или None если не найдено
        """
        date = date or datetime.now().strftime('%Y-%m-%d')
        filename = f"{group_name.replace(' ', '_')}.json"
        logger.debug(f"[SubstitutionService]: Поиск замен — группа={group_name}, дата={date}")

        for path in [
            os.path.join(self.substitutions_dir, date, filename),
            os.path.join(self.active_dir, filename),
        ]:
            if os.path.exists(path):
                try:
                    with open(path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    if data.get('date') == date:
                        logger.debug(f"[SubstitutionService]: Замены найдены — {path}")
                        return data
                except Exception as e:
                    logger.error(f"[SubstitutionService]: Ошибка чтения файла замен {path} — {e}")

        logger.debug(f"[SubstitutionService]: Замены не найдены — группа={group_name}, дата={date}")
        return None

    # ── ПРИМЕНЕНИЕ ───────────────────────────────────────────────────────────

    def apply_substitutions_to_schedule(self, schedule: List[Dict], group_name: str, date: str = None) -> List[Dict]:
        """
        Накладывает замены на базовое расписание группы.

        :param schedule: базовое расписание группы
        :param group_name: название группы
        :param date: дата для поиска замен 'YYYY-MM-DD'
        :return: расписание с применёнными заменами
        """
        subs = self.get_substitutions_for_group(group_name, date)
        if not subs or not subs.get('substitutions'):
            return schedule

        logger.debug(f"[SubstitutionService]: Применение замен — {len(subs['substitutions'])} записей для {group_name}")
        result = [l.copy() for l in schedule]

        for i, lesson in enumerate(result):
            sub = self._find_sub_for_lesson(lesson, subs['substitutions'])
            if sub:
                result[i].update({
                    'subject': sub['added_lesson']['subject'],
                    'teacher': sub['added_lesson']['teacher'],
                    'classroom': sub['added_lesson']['classroom'],
                    'has_substitution': True,
                })
                logger.debug(f"[SubstitutionService]: Замена применена — пара {lesson['lesson_number']}")
            else:
                result[i]['has_substitution'] = False

        for sub in subs['substitutions']:
            if not self._find_existing_lesson(result, sub):
                new = self._create_new_lesson(sub, date)
                if new:
                    result.append(new)
                    logger.debug(f"[SubstitutionService]: Добавлена новая пара из замены — {new['lesson_number']}")

        return result

    def _find_sub_for_lesson(self, lesson: Dict, subs: List[Dict]) -> Optional[Dict]:
        """Ищет замену для конкретной пары по номеру и подгруппе."""
        for sub in subs:
            removed = sub['removed_lesson']
            if removed['subject'] == removed['teacher'] == removed['classroom'] == '-':
                continue
            if (sub['lesson_number'] == lesson['lesson_number'] and
                    removed['subgroup'] == lesson.get('subgroup', 0)):
                return sub
        return None

    def _find_existing_lesson(self, schedule: List[Dict], sub: Dict) -> Optional[Dict]:
        """Проверяет, есть ли пара с таким номером и подгруппой в расписании."""
        for lesson in schedule:
            if (lesson['lesson_number'] == sub['lesson_number'] and
                    lesson.get('subgroup', 0) == sub['removed_lesson']['subgroup']):
                return lesson
        return None

    def _create_new_lesson(self, sub: Dict, date: str) -> Optional[Dict]:
        """Создаёт новую пару на основе записи замены (добавление пары)."""
        try:
            dt = datetime.strptime(date, '%Y-%m-%d')
            day_of_week = dt.weekday() + 1
            start_time, end_time = get_time_slots(day_of_week, sub['lesson_number'])
            return {
                'lesson_number': sub['lesson_number'],
                'start_time': start_time,
                'end_time': end_time,
                'subject': sub['added_lesson']['subject'],
                'teacher': sub['added_lesson']['teacher'],
                'classroom': sub['added_lesson']['classroom'],
                'week_type': 'yellow',
                'day_of_week': day_of_week,
                'subgroup': sub['added_lesson']['subgroup'],
                'has_substitution': True,
                'is_new_from_substitution': True,
            }
        except Exception as e:
            logger.error(f"[SubstitutionService]: Ошибка создания новой пары из замены — {e}")
            return None

    # ── ОЧИСТКА ──────────────────────────────────────────────────────────────

    def clear_old_substitutions(self, days_to_keep: int = 7):
        """
        Удаляет папки с заменами, дата которых старше указанного количества дней.

        :param days_to_keep: сколько дней хранить (по умолчанию 7)
        """
        logger.info(f"[SubstitutionService]: Очистка замен — удаляем старше {days_to_keep} дней")
        cutoff = datetime.now() - timedelta(days=days_to_keep)
        deleted = 0

        for item in os.listdir(self.substitutions_dir):
            if item == 'active':
                continue
            item_path = os.path.join(self.substitutions_dir, item)
            if not os.path.isdir(item_path):
                continue
            try:
                if datetime.strptime(item, '%Y-%m-%d') < cutoff:
                    shutil.rmtree(item_path)
                    deleted += 1
                    logger.debug(f"[SubstitutionService]: Удалена папка — {item}")
            except ValueError:
                pass

        logger.info(f"[SubstitutionService]: Очистка завершена — удалено {deleted} папок")

    def clear_all_substitutions_data(self) -> bool:
        """
        Полностью удаляет все данные замен и пересоздаёт пустые директории.

        :return: True при успехе, False при ошибке
        """
        logger.info("[SubstitutionService]: Полная очистка всех замен")
        try:
            if os.path.exists(self.substitutions_dir):
                shutil.rmtree(self.substitutions_dir)
            os.makedirs(self.substitutions_dir, exist_ok=True)
            os.makedirs(self.active_dir, exist_ok=True)
            logger.info("[SubstitutionService]: Полная очистка завершена успешно")
            return True
        except Exception as e:
            logger.error(f"[SubstitutionService]: Ошибка полной очистки замен — {e}")
            return False
