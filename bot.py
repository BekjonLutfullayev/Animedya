"""ANIMEDYA — entry point. Run: python bot.py"""
import asyncio
import logging
import os

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from config import settings
from database.database import Session, engine, init_db
from handlers import admin, anime, favorites, menu, premium, profile, start, subscription
from middlewares.subscription import SubscriptionMiddleware
from middlewares.throttling import DbSessionMiddleware, ThrottlingMiddleware
from services import payment_service, premium_service
from utils.logger import setup_logging

log = logging.getLogger("animedya")
JOB_INTERVAL = 600  # seconds


async def health_check(request):
    return web.json_response({"status": "ok", "bot": "ANIMEDYA"})


async def start_health_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_check)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    log.info("HTTP health server started on port %s", port)
    return runner


async def maintenance(bot: Bot) -> None:
    """Expire premium subscriptions and stale payment requests periodically."""
    while True:
        try:
            async with Session() as s:
                for uid in await premium_service.expire_premiums(s):
                    try:
                        await bot.send_message(
                            uid,
                            "⌛ Sizning 💎 PREMIUM obunangiz muddati tugadi.\n"
                            "Davom ettirish uchun: /start → 💎 ANIMEDYA PREMIUM"
                        )
                    except TelegramAPIError:
                        pass

                for pid, uid in await payment_service.expire_old(s):
                    try:
                        await bot.send_message(
                            uid,
                            f"⌛ To'lov so'rovi #{pid} muddati o'tdi. "
                            "Iltimos, qaytadan yuboring."
                        )
                    except TelegramAPIError:
                        pass

        except Exception:
            log.exception("Maintenance job failed")

        await asyncio.sleep(JOB_INTERVAL)


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.outer_middleware(DbSessionMiddleware())

    throttle = ThrottlingMiddleware()
    dp.message.outer_middleware(throttle)
    dp.callback_query.outer_middleware(throttle)

    guard = SubscriptionMiddleware()
    for r in (anime.router, favorites.router, profile.router, premium.router, menu.router):
        r.message.middleware(guard)
        r.callback_query.middleware(guard)

    # order matters: open routers -> admin -> protected -> fallbacks (menu last)
    dp.include_routers(
        start.router,
        subscription.router,
        admin.router,
        anime.router,
        favorites.router,
        profile.router,
        premium.router,
        menu.router
    )
    return dp


async def main() -> None:
    setup_logging(settings.LOG_LEVEL)

    await init_db()

    bot = Bot(
        settings.BOT_TOKEN,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML,
            link_preview_is_disabled=True
        )
    )

    dp = build_dispatcher()

    await bot.set_my_commands([
        BotCommand(command="start", description="Botni ishga tushirish"),
        BotCommand(command="menu", description="Bosh menyu"),
        BotCommand(command="cancel", description="Amalni bekor qilish")
    ])

    if not settings.admin_ids:
        log.warning("ADMIN_IDS is empty — admin panel is unavailable")

    job = asyncio.create_task(maintenance(bot))
    health_runner = None

    try:
        health_runner = await start_health_server()

        log.info("ANIMEDYA started as @%s", (await bot.get_me()).username)

        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types()
        )

    finally:
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)

        if health_runner:
            await health_runner.cleanup()

        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass