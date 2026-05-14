from aiogram import Router
from . import start, schedule, admin

router = Router()
router.include_router(start.router)
router.include_router(schedule.router)
router.include_router(admin.router)

__all__ = ['router']
