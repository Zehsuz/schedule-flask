"""
Краткое описание: Утилиты аутентификации — хэширование паролей, сессионные токены,
    валидация email и пароля.
Автор: Захаров Захар
"""

import re
from typing import Optional

import bcrypt
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

SESSION_MAX_AGE = 7 * 24 * 3600  # 7 дней


def hash_password(password: str) -> str:
    """Хэширует пароль с bcrypt (результат — строка)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Проверяет пароль против bcrypt-хэша."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_session_token(user_id: int, secret_key: str) -> str:
    """Создаёт подписанный токен сессии, содержащий user_id."""
    return URLSafeTimedSerializer(secret_key).dumps({"user_id": user_id})


def decode_session_token(token: str, secret_key: str) -> Optional[int]:
    """
    Декодирует токен сессии.

    :return: user_id или None если токен невалиден/просрочен
    """
    try:
        data = URLSafeTimedSerializer(secret_key).loads(token, max_age=SESSION_MAX_AGE)
        return data.get("user_id")
    except (BadSignature, SignatureExpired, Exception):
        return None


def validate_email(email: str) -> tuple:
    """
    Проверяет корректность email: наличие @ и домена с точкой.

    :return: (True, '') или (False, сообщение об ошибке)
    """
    email = email.strip()
    if not email:
        return False, "Email обязателен"
    if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return False, "Некорректный email — нужен формат user@domain.ru"
    return True, ""


def validate_password(password: str) -> tuple:
    """
    Проверяет надёжность пароля: минимум 8 символов, хотя бы одна буква и одна цифра.

    :return: (True, '') или (False, сообщение об ошибке)
    """
    if len(password) < 8:
        return False, "Пароль минимум 8 символов"
    if not any(c.isdigit() for c in password):
        return False, "Пароль должен содержать хотя бы одну цифру"
    if not any(c.isalpha() for c in password):
        return False, "Пароль должен содержать хотя бы одну букву"
    return True, ""
