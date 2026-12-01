import os
import secrets
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from config import Config
from database import connect_db, init_db

app = Flask(__name__)
app.config.from_object(Config)
Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
init_db()
def ensure_admin_from_env():
    username = os.environ.get("ADMIN_USERNAME", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    full_name = os.environ.get("ADMIN_FULL_NAME", "SchoolFinder Admin")

    if not username and not password:
        return

    if len(username) < 3 or len(password) < 8:
        raise RuntimeError("Invalid admin environment variables")

    conn = connect_db()

    try:
        user = conn.execute(
            "SELECT id, role FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        password_hash = generate_password_hash(password)

        if user:
            if user["role"] != "admin":
                raise RuntimeError("Admin username belongs to a student")

            conn.execute(
                "UPDATE users SET full_name=?, password_hash=? WHERE id=?",
                (full_name, password_hash, user["id"])
            )
        else:
            conn.execute(
                """INSERT INTO users
                (username, full_name, password_hash, role)
                VALUES (?, ?, ?, 'admin')""",
                (username, full_name, password_hash)
            )

        conn.commit()

    finally:
        conn.close()


ensure_admin_from_env()
CATEGORIES = [
    "کیف و کوله‌پشتی", "کتاب و دفتر", "لوازم‌التحریر", "لباس",
    "وسایل الکترونیکی", "بطری و ظرف غذا", "وسایل شخصی", "سایر"
]

@app.context_processor
def inject_globals():
    return {"current_user": get_current_user(), "categories": CATEGORIES}

def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    conn = connect_db()
    user = conn.execute("SELECT id, username, full_name, role FROM users WHERE id=?", (user_id,)).fetchone()
    conn.close()
    return user

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not get_current_user():
            flash("برای ادامه ابتدا وارد حساب کاربری شوید.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            flash("ابتدا وارد حساب مدیر شوید.", "warning")
            return redirect(url_for("login"))
        if user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]

def save_image(file):
    if not file or not file.filename:
        return ""
    if not allowed_file(file.filename):
        raise ValueError("فرمت تصویر باید PNG، JPG یا WEBP باشد.")
    ext = file.filename.rsplit(".", 1)[1].lower()
    name = secure_filename(secrets.token_hex(12) + "." + ext)
    file.save(os.path.join(app.config["UPLOAD_FOLDER"], name))
    return name

@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    conn = connect_db()
    sql = "SELECT * FROM items WHERE status IN ('available','pending')"
    params = []
    if q:
        sql += " AND (title LIKE ? OR description LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND category=?"
        params.append(category)
    sql += " ORDER BY id DESC"
    items = conn.execute(sql, params).fetchall()
    conn.close()
    return render_template("index.html", items=items, q=q, selected_category=category)

@app.route("/item/<int:item_id>")
def item_detail(item_id):
    conn = connect_db()
    item = conn.execute("SELECT * FROM items WHERE id=? AND status IN ('available','pending')", (item_id,)).fetchone()
    conn.close()
    if not item:
        abort(404)
    return render_template("item_detail.html", item=item)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        full_name = request.form.get("full_name", "").strip()
        password = request.form.get("password", "")
        if len(username) < 3 or len(full_name) < 2 or len(password) < 8:
            flash("نام کاربری حداقل ۳ حرف، نام کامل و رمز عبور حداقل ۸ کاراکتر لازم است.", "error")
            return render_template("auth/register.html")
        conn = connect_db()
        try:
            conn.execute("INSERT INTO users(username,full_name,password_hash,role) VALUES(?,?,?,'student')",
                         (username, full_name, generate_password_hash(password)))
            conn.commit()
            flash("حساب کاربری ساخته شد. حالا وارد شوید.", "success")
            return redirect(url_for("login"))
        except Exception:
            flash("این نام کاربری قبلاً استفاده شده است.", "error")
        finally:
            conn.close()
    return render_template("auth/register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        conn = connect_db()
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash("خوش آمدید.", "success")
            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("student_dashboard"))
        flash("نام کاربری یا رمز عبور اشتباه است.", "error")
    return render_template("auth/login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("از حساب خارج شدید.", "success")
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def student_dashboard():
    user = get_current_user()
    conn = connect_db()
    reports = conn.execute("SELECT * FROM lost_reports WHERE user_id=? ORDER BY id DESC", (user["id"],)).fetchall()
    claims = conn.execute("""SELECT claims.*, items.title AS item_title FROM claims
        JOIN items ON items.id=claims.item_id WHERE claims.user_id=? ORDER BY claims.id DESC""",
        (user["id"],)).fetchall()
    conn.close()
    return render_template("student/dashboard.html", reports=reports, claims=claims)

@app.route("/report-lost", methods=["GET", "POST"])
@login_required
def report_lost():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        location = request.form.get("last_location", "").strip()
        lost_date = request.form.get("lost_date", "").strip()
        if not title or category not in CATEGORIES:
            flash("عنوان و دسته‌بندی معتبر وارد کنید.", "error")
        else:
            conn = connect_db()
            conn.execute("""INSERT INTO lost_reports(user_id,title,description,category,last_location,lost_date)
                VALUES(?,?,?,?,?,?)""", (session["user_id"],title,description,category,location,lost_date))
            conn.commit()
            conn.close()
            flash("گزارش گم‌شدن ثبت شد.", "success")
            return redirect(url_for("student_dashboard"))
    return render_template("student/report_lost.html")

@app.route("/claim/<int:item_id>", methods=["POST"])
@login_required
def claim_item(item_id):
    message = request.form.get("message", "").strip()
    conn = connect_db()
    item = conn.execute("SELECT * FROM items WHERE id=? AND status='available'", (item_id,)).fetchone()
    if not item:
        conn.close()
        flash("این وسیله در حال حاضر برای درخواست در دسترس نیست.", "warning")
        return redirect(url_for("index"))
    existing = conn.execute("SELECT id FROM claims WHERE item_id=? AND user_id=? AND status IN ('pending','approved')",
                            (item_id, session["user_id"])).fetchone()
    if existing:
        conn.close()
        flash("برای این وسیله قبلاً درخواست فعال ثبت کرده‌اید.", "warning")
        return redirect(url_for("item_detail", item_id=item_id))
    conn.execute("INSERT INTO claims(item_id,user_id,message) VALUES(?,?,?)",
                 (item_id, session["user_id"], message))
    conn.execute("UPDATE items SET status='pending' WHERE id=?", (item_id,))
    conn.commit()
    conn.close()
    flash("درخواست شما ثبت شد و پس از بررسی مسئول مدرسه اطلاع‌رسانی می‌شود.", "success")
    return redirect(url_for("student_dashboard"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = connect_db()
    stats = {
        "items": conn.execute("SELECT COUNT(*) FROM items").fetchone()[0],
        "available": conn.execute("SELECT COUNT(*) FROM items WHERE status='available'").fetchone()[0],
        "pending": conn.execute("SELECT COUNT(*) FROM claims WHERE status='pending'").fetchone()[0],
        "returned": conn.execute("SELECT COUNT(*) FROM items WHERE status='returned'").fetchone()[0],
        "reports": conn.execute("SELECT COUNT(*) FROM lost_reports WHERE status='open'").fetchone()[0],
    }
    claims = conn.execute("""SELECT claims.*, items.title AS item_title, users.full_name
        FROM claims JOIN items ON items.id=claims.item_id
        JOIN users ON users.id=claims.user_id ORDER BY claims.id DESC LIMIT 8""").fetchall()
    conn.close()
    return render_template("admin/dashboard.html", stats=stats, claims=claims)

@app.route("/admin/items", methods=["GET", "POST"])
@admin_required
def admin_items():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        location = request.form.get("location", "").strip()
        found_date = request.form.get("found_date", "").strip()
        try:
            if not title or category not in CATEGORIES:
                raise ValueError("عنوان و دسته‌بندی معتبر لازم است.")
            image = save_image(request.files.get("image"))
            conn = connect_db()
            conn.execute("""INSERT INTO items(title,description,category,location,found_date,image,created_by)
                VALUES(?,?,?,?,?,?,?)""",
                (title,description,category,location,found_date,image,session["user_id"]))
            conn.commit()
            conn.close()
            flash("وسیله با موفقیت ثبت شد.", "success")
            return redirect(url_for("admin_items"))
        except ValueError as exc:
            flash(str(exc), "error")
    conn = connect_db()
    items = conn.execute("SELECT * FROM items ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("admin/items.html", items=items)

@app.route("/admin/item/<int:item_id>/status", methods=["POST"])
@admin_required
def admin_item_status(item_id):
    status = request.form.get("status")
    if status not in {"available", "archived", "returned"}:
        abort(400)
    conn = connect_db()
    conn.execute("UPDATE items SET status=? WHERE id=?", (status,item_id))
    if status == "returned":
        conn.execute("UPDATE claims SET status='completed' WHERE item_id=? AND status='approved'", (item_id,))
    conn.commit()
    conn.close()
    flash("وضعیت وسیله به‌روزرسانی شد.", "success")
    return redirect(url_for("admin_items"))

@app.route("/admin/claims")
@admin_required
def admin_claims():
    conn = connect_db()
    claims = conn.execute("""SELECT claims.*, items.title AS item_title, users.full_name, users.username
        FROM claims JOIN items ON items.id=claims.item_id
        JOIN users ON users.id=claims.user_id ORDER BY claims.id DESC""").fetchall()
    conn.close()
    return render_template("admin/claims.html", claims=claims)

@app.route("/admin/claim/<int:claim_id>", methods=["POST"])
@admin_required
def admin_claim_action(claim_id):
    action = request.form.get("action")
    if action not in {"approved", "rejected"}:
        abort(400)
    conn = connect_db()
    claim = conn.execute("SELECT * FROM claims WHERE id=? AND status='pending'", (claim_id,)).fetchone()
    if not claim:
        conn.close()
        flash("این درخواست قبلاً بررسی شده یا وجود ندارد.", "warning")
        return redirect(url_for("admin_claims"))
    conn.execute("UPDATE claims SET status=? WHERE id=?", (action,claim_id))
    if action == "approved":
        conn.execute("UPDATE items SET status='pending' WHERE id=?", (claim["item_id"],))
    else:
        conn.execute("UPDATE items SET status='available' WHERE id=? AND status='pending'", (claim["item_id"],))
    conn.commit()
    conn.close()
    flash("درخواست بررسی شد. تحویل نهایی باید حضوری انجام شود.", "success")
    return redirect(url_for("admin_claims"))

@app.route("/admin/reports")
@admin_required
def admin_reports():
    conn = connect_db()
    reports = conn.execute("""SELECT lost_reports.*, users.full_name, users.username
        FROM lost_reports JOIN users ON users.id=lost_reports.user_id ORDER BY lost_reports.id DESC""").fetchall()
    conn.close()
    return render_template("admin/reports.html", reports=reports)

@app.route("/admin/report/<int:report_id>/close", methods=["POST"])
@admin_required
def close_report(report_id):
    conn = connect_db()
    conn.execute("UPDATE lost_reports SET status='closed' WHERE id=?", (report_id,))
    conn.commit()
    conn.close()
    flash("گزارش بسته شد.", "success")
    return redirect(url_for("admin_reports"))

@app.errorhandler(403)
def forbidden(error):
    return render_template("errors/error.html", code=403, message="شما اجازه دسترسی به این صفحه را ندارید."), 403

@app.errorhandler(404)
def not_found(error):
    return render_template("errors/error.html", code=404, message="صفحه یا وسیله موردنظر پیدا نشد."), 404

if __name__ == "__main__":
    app.run(debug=True)
