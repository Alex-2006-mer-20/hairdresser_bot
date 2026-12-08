import logging
import time
from datetime import datetime, timedelta

from bot_in import bot
from database.database__init__ import db_connection
from config import REMINDER_HOURS_BEFORE, REMINDER_CHECK_INTERVAL

log = logging.getLogger(__name__)


def process_reminders_and_cleanup():
    now = datetime.now()
    with db_connection() as db:
        # 1) Напоминания: брони, где reminder_sent=0 и время попадает в окно (now + REMINDER_HOURS_BEFORE) .. +59 минут
        window_start = now + timedelta(hours=REMINDER_HOURS_BEFORE)
        window_end = window_start + timedelta(minutes=59)
        target_date = window_start.date().isoformat()
        rows = db.execute(
            "SELECT b.id, b.booking_time, b.client_id FROM bookings b "
            "WHERE b.booking_date=? AND b.status='booked' AND b.reminder_sent=0", (target_date,)
        ).fetchall()
        for r in rows:
            hh, mm = map(int, r["booking_time"].split(":"))
            booking_dt = datetime.combine(window_start.date(), datetime.min.time()).replace(hour=hh, minute=mm)
            if window_start <= booking_dt <= window_end:
                try:
                    bot.send_message(
                        r["client_id"],
                        f"🔔 Напоминание: у вас запись через {REMINDER_HOURS_BEFORE} часов — {r['booking_time']} {target_date}.")
                except Exception:
                    # не помечаем как отправленное, попробуем в следующий проход
                    log.exception("Не удалось отправить напоминание клиенту %s", r["client_id"])
                    continue
                db.execute("UPDATE bookings SET reminder_sent=1 WHERE id=?", (r["id"],))

        # 2) Cleanup: прошедшие записи (время < now - 1h) помечаем как done
        cutoff_time = now - timedelta(hours=1)
        rows = db.execute("SELECT id, booking_date, booking_time FROM bookings WHERE status='booked'").fetchall()
        for r in rows:
            try:
                bd = datetime.fromisoformat(r["booking_date"]).date()
                hh, mm = map(int, r["booking_time"].split(":"))
            except ValueError:
                log.warning("Некорректная запись id=%s: %s %s", r["id"], r["booking_date"], r["booking_time"])
                continue
            booking_dt = datetime.combine(bd, datetime.min.time()).replace(hour=hh, minute=mm)
            if booking_dt < cutoff_time:
                db.execute("UPDATE bookings SET status='done' WHERE id=?", (r["id"],))


def reminder_and_cleanup_loop():
    while True:
        try:
            process_reminders_and_cleanup()
        except Exception:
            # цикл не должен умирать, но ошибки теперь видны в консоли
            log.exception("Ошибка в цикле напоминаний")
        time.sleep(REMINDER_CHECK_INTERVAL)
