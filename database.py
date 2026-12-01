import sqlite3
from pathlib import Path
from config import Config

def connect_db():
    Path(Config.DATABASE).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(Config.DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = connect_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student' CHECK(role IN ('student','admin')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL,
        location TEXT NOT NULL DEFAULT '',
        found_date TEXT NOT NULL DEFAULT '',
        image TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'available'
            CHECK(status IN ('available','pending','returned','archived')),
        created_by INTEGER,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
    );
    CREATE TABLE IF NOT EXISTS lost_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL,
        last_location TEXT NOT NULL DEFAULT '',
        lost_date TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'open'
            CHECK(status IN ('open','matched','closed')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS claims (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        message TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK(status IN ('pending','approved','rejected','completed')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(item_id) REFERENCES items(id) ON DELETE CASCADE,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
    CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
    CREATE INDEX IF NOT EXISTS idx_claims_status ON claims(status);
    """)
    count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    if count == 0:
        demo = [
            ("جامدادی آبی", "جامدادی پارچه‌ای آبی‌رنگ با زیپ مشکی", "لوازم‌التحریر", "طبقه اول، راهرو", "۱۴۰۵/۰۹/۰۵"),
            ("کتاب علوم نهم", "یک جلد کتاب علوم پایه نهم", "کتاب و دفتر", "آزمایشگاه", "۱۴۰۵/۰۹/۰۴"),
            ("بطری آب استیل", "بطری آب استیل نقره‌ای", "وسایل شخصی", "حیاط مدرسه", "۱۴۰۵/۰۹/۰۳"),
            ("شال‌گردن سرمه‌ای", "شال‌گردن بافتنی سرمه‌ای", "لباس", "سالن ورزشی", "۱۴۰۵/۰۹/۰۲"),
            ("دفتر ریاضی", "دفتر ۸۰ برگ با جلد سبز", "کتاب و دفتر", "کلاس ۹/۲", "۱۴۰۵/۰۹/۰۱"),
            ("کلید کوچک", "یک کلید معمولی با جاکلیدی ساده", "وسایل شخصی", "کنار دفتر مدرسه", "۱۴۰۵/۰۸/۲۹"),
            ("کیف ورزشی", "کیف ورزشی مشکی", "کیف و کوله‌پشتی", "رختکن", "۱۴۰۵/۰۸/۲۸"),
            ("خط‌کش ۳۰ سانتی", "خط‌کش شفاف", "لوازم‌التحریر", "کتابخانه", "۱۴۰۵/۰۸/۲۷"),
            ("ماشین‌حساب", "ماشین‌حساب علمی با قاب سرمه‌ای", "وسایل الکترونیکی", "کلاس ۹/۱", "۱۴۰۵/۰۸/۲۶"),
            ("ظرف غذا", "ظرف غذای آبی دردار", "بطری و ظرف غذا", "سلف", "۱۴۰۵/۰۸/۲۵"),
        ]
        conn.executemany("""INSERT INTO items
            (title,description,category,location,found_date)
            VALUES (?,?,?,?,?)""", demo)
    conn.commit()
    conn.close()
