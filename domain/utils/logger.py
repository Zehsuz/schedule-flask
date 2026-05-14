"""
Краткое описание: Утилита настройки логирования. Создаёт логгер с двумя обработчиками:
    вывод в консоль (DEBUG) и запись в timestamped файл в папке logs/ (INFO).
Автор: Захаров Захар
"""

import logging
import os
import sys
from datetime import datetime

# Папка logs/ создаётся в корне проекта (два уровня вверх от этого файла)
_UTILS_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(_UTILS_DIR)))
_LOGS_DIR = os.path.join(_ROOT_DIR, 'logs')


def get_logger(name: str) -> logging.Logger:
    """
    Создаёт и возвращает настроенный логгер для указанного модуля.
    Добавляет обработчик консоли (уровень DEBUG) и обработчик файла (уровень INFO).
    Каждый вызов создаёт новый файл с меткой времени в имени.

    :param name: имя логгера (обычно __name__ вызывающего модуля)
    :return: настроенный экземпляр logging.Logger
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    for handler in logger.handlers[:]:
        logger.removeHandler(handler)

    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    console_handler.setLevel(logging.DEBUG)
    logger.addHandler(console_handler)

    os.makedirs(_LOGS_DIR, exist_ok=True)
    log_file = os.path.join(_LOGS_DIR, f'bot_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log')
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.INFO)
    logger.addHandler(file_handler)

    return logger
