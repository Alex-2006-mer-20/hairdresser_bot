import sqlite3
from contextlib import contextmanager
from datetime import datetime
from telebot import types

DB_PATH = "hair_salon_bot.sqlite3"
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

@contextmanager
def db_connection():
    """Отдельное соединение на каждую операцию.

    Общий глобальный cursor нельзя использовать из нескольких потоков
    (telebot обрабатывает сообщения в пуле потоков + работает поток напоминаний),
    иначе: sqlite3.ProgrammingError: Recursive use of cursors not allowed.
    """
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

# Create tables (initial schema includes fields we'll need).
cur.execute("""
CREATE TABLE IF NOT EXISTS clients (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    full_name TEXT,
    registered_at TEXT NOT NULL
)
""")


cur.execute("""
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL,
    booking_date TEXT NOT NULL,  -- YYYY-MM-DD
    booking_time TEXT NOT NULL,  -- HH:MM
    status TEXT NOT NULL DEFAULT 'booked',  -- booked | canceled | done
    created_at TEXT NOT NULL,
    reminder_sent INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY(client_id) REFERENCES clients(user_id)
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS day_offs (
    date TEXT PRIMARY KEY -- YYYY-MM-DD manual day off
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS weekday_offs (
    weekday INTEGER PRIMARY KEY -- 0=Monday ... 6=Sunday
)
""")

conn.commit()



def ensure_client(user: types.User | int, username: str = "", full_name: str = ""):
    """
    Ensure client exists. `user` may be telegram user object or integer (user_id).
    If user is int and negative, it's an offline client.
    """
    uid = user.id if hasattr(user, "id") else user
    if not username:
        username = getattr(user, "username", None) or ""
    if not full_name:
        # last_name у Telegram-пользователя часто None -> не вставляем слово "None"
        full_name = " ".join(filter(None, [getattr(user, "first_name", None), getattr(user, "last_name", None)]))
    with db_connection() as db:
        db.execute(
            "INSERT INTO clients(user_id, username, full_name, registered_at) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name",
            (uid, username, full_name, datetime.now().isoformat()))



