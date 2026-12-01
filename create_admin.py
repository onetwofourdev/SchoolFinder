from getpass import getpass
from werkzeug.security import generate_password_hash
from database import connect_db, init_db

init_db()
print("ساخت حساب مدیر SchoolFinder")
username = input("نام کاربری مدیر: ").strip().lower()
full_name = input("نام کامل: ").strip()
password = getpass("رمز عبور (حداقل 8 کاراکتر): ")
if len(username) < 3 or len(full_name) < 2 or len(password) < 8:
    raise SystemExit("اطلاعات واردشده معتبر نیست.")
conn = connect_db()
try:
    conn.execute("INSERT INTO users(username,full_name,password_hash,role) VALUES(?,?,?,'admin')",
                 (username, full_name, generate_password_hash(password)))
    conn.commit()
    print("حساب مدیر ساخته شد. اطلاعات ورود را محرمانه نگه دارید.")
except Exception:
    print("این نام کاربری قبلاً وجود دارد.")
finally:
    conn.close()
