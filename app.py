"""
图书借阅管理系统 - Flask Web Application
角色：系统管理员、读者、工作人员
功能：图书管理、借书、还书、超期罚款
"""
import sqlite3
import os
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, g

app = Flask(__name__)
app.secret_key = 'library_management_secret_key_2025'
DATABASE = os.path.join(os.path.dirname(__file__), 'library.db')

# ==================== 数据库工具 ====================

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    """初始化数据库表结构并插入示例数据"""
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")
    cursor = db.cursor()

    # 用户表（管理员、读者、工作人员统一存储）
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'reader', 'staff')),
            phone TEXT DEFAULT '',
            status TEXT DEFAULT 'active' CHECK(status IN ('active', 'inactive'))
        )
    """)

    # 图书表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            publisher TEXT DEFAULT '',
            price REAL DEFAULT 0.0,
            status TEXT DEFAULT 'available' CHECK(status IN ('available', 'borrowed'))
        )
    """)

    # 借阅记录表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS borrow_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            book_id INTEGER NOT NULL,
            borrow_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            return_date TEXT,
            fine REAL DEFAULT 0.0,
            status TEXT DEFAULT 'borrowed' CHECK(status IN ('borrowed', 'returned')),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (book_id) REFERENCES books(id)
        )
    """)

    # 检查是否已有数据
    existing = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if existing > 0:
        db.close()
        return

    # ========== 插入示例数据 ==========

    # 管理员
    cursor.execute(
        "INSERT INTO users (username, password, name, role, phone) VALUES (?, ?, ?, ?, ?)",
        ('admin', 'admin123', '系统管理员', 'admin', '13800000000')
    )

    # 工作人员
    cursor.execute(
        "INSERT INTO users (username, password, name, role, phone) VALUES (?, ?, ?, ?, ?)",
        ('zhangong', '123456', '张工', 'staff', '13800000001')
    )
    cursor.execute(
        "INSERT INTO users (username, password, name, role, phone) VALUES (?, ?, ?, ?, ?)",
        ('ligong', '123456', '李工', 'staff', '13800000002')
    )

    # 读者
    readers = [
        ('xiaoming', '123456', '小明', 'reader', '13900000001'),
        ('xiaoliang', '123456', '小亮', 'reader', '13900000002'),
        ('xiaohong', '123456', '小红', 'reader', '13900000003'),
        ('xiaogang', '123456', '小刚', 'reader', '13900000004'),
        ('xiaomei', '123456', '小美', 'reader', '13900000005'),
    ]
    for r in readers:
        cursor.execute(
            "INSERT INTO users (username, password, name, role, phone) VALUES (?, ?, ?, ?, ?)", r
        )

    # 图书
    books = [
        ('数据库系统概论', '王珊', '高等教育出版社', 39.00),
        ('计算机网络', '谢希仁', '电子工业出版社', 45.00),
        ('操作系统概念', 'Abraham Silberschatz', '机械工业出版社', 69.00),
        ('数据结构与算法分析', 'Mark Allen Weiss', '机械工业出版社', 55.00),
        ('计算机组成原理', '唐朔飞', '高等教育出版社', 42.00),
        ('Python编程从入门到实践', 'Eric Matthes', '人民邮电出版社', 89.00),
        ('人工智能导论', '李德毅', '清华大学出版社', 59.00),
        ('算法导论', 'Thomas H. Cormen', '机械工业出版社', 128.00),
        ('软件工程导论', '张海藩', '清华大学出版社', 49.00),
        ('编译原理', 'Alfred V. Aho', '机械工业出版社', 79.00),
        ('离散数学及其应用', 'Kenneth H. Rosen', '机械工业出版社', 99.00),
        ('计算机图形学', '孙家广', '清华大学出版社', 39.00),
        ('设计模式', 'Erich Gamma', '机械工业出版社', 45.00),
        ('深入理解计算机系统', 'Randal E. Bryant', '机械工业出版社', 119.00),
    ]
    for b in books:
        cursor.execute(
            "INSERT INTO books (title, author, publisher, price) VALUES (?, ?, ?, ?)", b
        )

    # 示例借阅记录（小明借了2本书，小亮借了1本）
    cursor.execute(
        "INSERT INTO borrow_records (user_id, book_id, borrow_date, due_date, status) VALUES (?, ?, ?, ?, ?)",
        (4, 1, '2025-05-20', '2025-06-20', 'returned')
    )
    cursor.execute(
        "INSERT INTO borrow_records (user_id, book_id, borrow_date, due_date, status) VALUES (?, ?, ?, ?, ?)",
        (4, 2, '2025-06-01', '2025-07-01', 'borrowed')
    )
    cursor.execute(
        "INSERT INTO borrow_records (user_id, book_id, borrow_date, due_date, status) VALUES (?, ?, ?, ?, ?)",
        (5, 3, '2025-05-15', '2025-06-15', 'borrowed')
    )

    # 更新已借出图书的状态
    cursor.execute("UPDATE books SET status = 'borrowed' WHERE id IN (2, 3)")

    db.commit()
    db.close()
    print("数据库初始化完成！示例数据已插入。")

# ==================== 登录验证装饰器 ====================

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_role' not in session or session['user_role'] not in roles:
                flash('权限不足', 'danger')
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# ==================== 辅助函数 ====================

def calc_fine(borrow_id):
    """计算某条借阅记录的超期罚款"""
    db = get_db()
    record = db.execute(
        "SELECT due_date, return_date FROM borrow_records WHERE id = ?", (borrow_id,)
    ).fetchone()
    if not record or not record['return_date']:
        return 0.0
    due = datetime.strptime(record['due_date'], '%Y-%m-%d')
    returned = datetime.strptime(record['return_date'], '%Y-%m-%d')
    days = (returned - due).days
    return max(0, days)  # 每天1元

# ==================== 路由 ====================

@app.route('/')
def index():
    if 'user_id' in session:
        role = session.get('user_role')
        if role == 'admin':
            return redirect(url_for('admin_dashboard'))
        elif role == 'reader':
            return redirect(url_for('reader_dashboard'))
        elif role == 'staff':
            return redirect(url_for('staff_dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username = ? AND password = ?",
            (username, password)
        ).fetchone()
        if user:
            if user['status'] == 'inactive':
                flash('该账号已被禁用，请联系管理员', 'danger')
                return render_template('login.html')
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['user_name'] = user['name']
            session['user_role'] = user['role']
            flash(f'欢迎回来，{user["name"]}！', 'success')
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif user['role'] == 'reader':
                return redirect(url_for('reader_dashboard'))
            elif user['role'] == 'staff':
                return redirect(url_for('staff_dashboard'))
        else:
            flash('用户名或密码错误', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        name = request.form.get('name', '').strip()
        phone = request.form.get('phone', '').strip()
        if not username or not password or not name:
            flash('请填写完整信息', 'danger')
            return render_template('register.html')
        db = get_db()
        existing = db.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()
        if existing:
            flash('用户名已存在', 'danger')
            return render_template('register.html')
        db.execute(
            "INSERT INTO users (username, password, name, role, phone) VALUES (?, ?, ?, 'reader', ?)",
            (username, password, name, phone)
        )
        db.commit()
        flash('注册成功，请登录', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('已退出登录', 'info')
    return redirect(url_for('login'))

# ==================== 管理员 ====================

@app.route('/admin/dashboard')
@login_required
@role_required('admin')
def admin_dashboard():
    db = get_db()
    reader_count = db.execute("SELECT COUNT(*) FROM users WHERE role='reader'").fetchone()[0]
    staff_count = db.execute("SELECT COUNT(*) FROM users WHERE role='staff'").fetchone()[0]
    book_count = db.execute("SELECT COUNT(*) FROM books").fetchone()[0]
    borrow_count = db.execute("SELECT COUNT(*) FROM borrow_records WHERE status='borrowed'").fetchone()[0]
    overdue = db.execute("""
        SELECT COUNT(*) FROM borrow_records
        WHERE status = 'borrowed' AND date(due_date) < date('now')
    """).fetchone()[0]
    return render_template('admin_dashboard.html',
        reader_count=reader_count, staff_count=staff_count,
        book_count=book_count, borrow_count=borrow_count, overdue_count=overdue)

@app.route('/admin/books')
@login_required
@role_required('admin')
def admin_books():
    db = get_db()
    books = db.execute("SELECT * FROM books ORDER BY id").fetchall()
    return render_template('admin_books.html', books=books)

@app.route('/admin/books/add', methods=['POST'])
@login_required
@role_required('admin')
def admin_add_book():
    title = request.form.get('title', '').strip()
    author = request.form.get('author', '').strip()
    publisher = request.form.get('publisher', '').strip()
    price = request.form.get('price', '0').strip()
    if not title or not author:
        flash('书名和作者不能为空', 'danger')
        return redirect(url_for('admin_books'))
    db = get_db()
    db.execute(
        "INSERT INTO books (title, author, publisher, price) VALUES (?, ?, ?, ?)",
        (title, author, publisher, float(price) if price else 0)
    )
    db.commit()
    flash('添加成功', 'success')
    return redirect(url_for('admin_books'))

@app.route('/admin/books/edit/<int:bid>', methods=['POST'])
@login_required
@role_required('admin')
def admin_edit_book(bid):
    title = request.form.get('title', '').strip()
    author = request.form.get('author', '').strip()
    publisher = request.form.get('publisher', '').strip()
    price = request.form.get('price', '0').strip()
    db = get_db()
    db.execute(
        "UPDATE books SET title=?, author=?, publisher=?, price=? WHERE id=?",
        (title, author, publisher, float(price) if price else 0, bid)
    )
    db.commit()
    flash('修改成功', 'success')
    return redirect(url_for('admin_books'))

@app.route('/admin/books/delete/<int:bid>')
@login_required
@role_required('admin')
def admin_delete_book(bid):
    db = get_db()
    # 检查是否被借出
    record = db.execute(
        "SELECT id FROM borrow_records WHERE book_id=? AND status='borrowed'", (bid,)
    ).fetchone()
    if record:
        flash('该图书已被借出，不能删除', 'danger')
    else:
        db.execute("DELETE FROM borrow_records WHERE book_id=?", (bid,))
        db.execute("DELETE FROM books WHERE id=?", (bid,))
        db.commit()
        flash('删除成功', 'success')
    return redirect(url_for('admin_books'))

@app.route('/admin/readers')
@login_required
@role_required('admin')
def admin_readers():
    db = get_db()
    readers = db.execute(
        "SELECT * FROM users WHERE role='reader' ORDER BY id"
    ).fetchall()
    return render_template('admin_readers.html', readers=readers)

@app.route('/admin/readers/add', methods=['POST'])
@login_required
@role_required('admin')
def admin_add_reader():
    name = request.form.get('name', '').strip()
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()
    phone = request.form.get('phone', '').strip()
    if not name or not username or not password:
        flash('请填写完整信息', 'danger')
        return redirect(url_for('admin_readers'))
    db = get_db()
    if db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
        flash('用户名已存在', 'danger')
        return redirect(url_for('admin_readers'))
    db.execute(
        "INSERT INTO users (username, password, name, role, phone) VALUES (?, ?, ?, 'reader', ?)",
        (username, password, name, phone)
    )
    db.commit()
    flash('添加读者成功', 'success')
    return redirect(url_for('admin_readers'))

@app.route('/admin/readers/status/<int:uid>')
@login_required
@role_required('admin')
def admin_toggle_reader(uid):
    db = get_db()
    user = db.execute("SELECT status FROM users WHERE id=?", (uid,)).fetchone()
    if user:
        new_status = 'inactive' if user['status'] == 'active' else 'active'
        db.execute("UPDATE users SET status=? WHERE id=?", (new_status, uid))
        db.commit()
        flash(f'状态已切换为{"正常" if new_status == "active" else "禁用"}', 'success')
    return redirect(url_for('admin_readers'))

@app.route('/admin/staff')
@login_required
@role_required('admin')
def admin_staff():
    db = get_db()
    staff_list = db.execute(
        "SELECT * FROM users WHERE role='staff' ORDER BY id"
    ).fetchall()
    return render_template('admin_staff.html', staff_list=staff_list)

@app.route('/admin/staff/add', methods=['POST'])
@login_required
@role_required('admin')
def admin_add_staff():
    name = request.form.get('name', '').strip()
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()
    phone = request.form.get('phone', '').strip()
    if not name or not username or not password:
        flash('请填写完整信息', 'danger')
        return redirect(url_for('admin_staff'))
    db = get_db()
    if db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
        flash('用户名已存在', 'danger')
        return redirect(url_for('admin_staff'))
    db.execute(
        "INSERT INTO users (username, password, name, role, phone) VALUES (?, ?, ?, 'staff', ?)",
        (username, password, name, phone)
    )
    db.commit()
    flash('添加工作人员成功', 'success')
    return redirect(url_for('admin_staff'))

@app.route('/admin/records')
@login_required
@role_required('admin')
def admin_records():
    db = get_db()
    records = db.execute("""
        SELECT br.*, u.name AS user_name, b.title AS book_title
        FROM borrow_records br
        JOIN users u ON br.user_id = u.id
        JOIN books b ON br.book_id = b.id
        ORDER BY br.borrow_date DESC
    """).fetchall()
    today = datetime.now().strftime('%Y-%m-%d')
    return render_template('admin_records.html', records=records, today=today)

# ==================== 读者 ====================

@app.route('/reader/dashboard')
@login_required
@role_required('reader')
def reader_dashboard():
    db = get_db()
    user_id = session['user_id']
    borrowing = db.execute("""
        SELECT br.*, b.title, b.author
        FROM borrow_records br
        JOIN books b ON br.book_id = b.id
        WHERE br.user_id = ? AND br.status = 'borrowed'
        ORDER BY br.borrow_date DESC
    """, (user_id,)).fetchall()

    # 检查超期
    today = datetime.now().strftime('%Y-%m-%d')
    overdue_books = []
    for b in borrowing:
        if b['due_date'] < today:
            days = (datetime.strptime(today, '%Y-%m-%d') - datetime.strptime(b['due_date'], '%Y-%m-%d')).days
            overdue_books.append({**dict(b), 'overdue_days': days})

    return render_template('reader_dashboard.html',
        borrowing=borrowing, overdue_books=overdue_books, today=today)

@app.route('/reader/books')
@login_required
@role_required('reader')
def reader_books():
    db = get_db()
    search = request.args.get('search', '').strip()
    if search:
        books = db.execute(
            "SELECT * FROM books WHERE (title LIKE ? OR author LIKE ?) ORDER BY id",
            (f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        books = db.execute("SELECT * FROM books ORDER BY id").fetchall()
    return render_template('reader_books.html', books=books, search=search)

@app.route('/reader/borrow/<int:bid>')
@login_required
@role_required('reader')
def reader_borrow(bid):
    db = get_db()
    user_id = session['user_id']
    # 检查读者状态
    user = db.execute("SELECT status FROM users WHERE id=?", (user_id,)).fetchone()
    if user['status'] == 'inactive':
        flash('您的账号已被禁用，无法借书', 'danger')
        return redirect(url_for('reader_books'))
    # 检查是否已借出
    book = db.execute("SELECT * FROM books WHERE id=?", (bid,)).fetchone()
    if not book:
        flash('图书不存在', 'danger')
        return redirect(url_for('reader_books'))
    if book['status'] == 'borrowed':
        flash('该图书已被借出', 'warning')
        return redirect(url_for('reader_books'))
    # 借书
    today = datetime.now().strftime('%Y-%m-%d')
    due_date = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
    db.execute(
        "INSERT INTO borrow_records (user_id, book_id, borrow_date, due_date) VALUES (?, ?, ?, ?)",
        (user_id, bid, today, due_date)
    )
    db.execute("UPDATE books SET status='borrowed' WHERE id=?", (bid,))
    db.commit()
    flash(f'借阅成功！应还日期：{due_date}', 'success')
    return redirect(url_for('reader_books'))

@app.route('/reader/return/<int:record_id>')
@login_required
@role_required('reader')
def reader_return(record_id):
    db = get_db()
    user_id = session['user_id']
    record = db.execute(
        "SELECT * FROM borrow_records WHERE id=? AND user_id=? AND status='borrowed'",
        (record_id, user_id)
    ).fetchone()
    if not record:
        flash('找不到该借阅记录', 'danger')
        return redirect(url_for('reader_dashboard'))

    today = datetime.now().strftime('%Y-%m-%d')
    fine = 0.0
    due_date = record['due_date']
    if today > due_date:
        days = (datetime.strptime(today, '%Y-%m-%d') - datetime.strptime(due_date, '%Y-%m-%d')).days
        fine = float(days)

    db.execute(
        "UPDATE borrow_records SET return_date=?, fine=?, status='returned' WHERE id=?",
        (today, fine, record_id)
    )
    db.execute("UPDATE books SET status='available' WHERE id=?", (record['book_id'],))
    db.commit()
    if fine > 0:
        flash(f'还书成功！超期 {int(fine)} 天，需缴纳罚款 {fine:.0f} 元', 'warning')
    else:
        flash('还书成功！', 'success')
    return redirect(url_for('reader_dashboard'))

@app.route('/reader/history')
@login_required
@role_required('reader')
def reader_history():
    db = get_db()
    user_id = session['user_id']
    records = db.execute("""
        SELECT br.*, b.title, b.author
        FROM borrow_records br
        JOIN books b ON br.book_id = b.id
        WHERE br.user_id = ?
        ORDER BY br.borrow_date DESC
    """, (user_id,)).fetchall()
    return render_template('reader_history.html', records=records)

# ==================== 工作人员 ====================

@app.route('/staff/dashboard')
@login_required
@role_required('staff')
def staff_dashboard():
    db = get_db()
    # 所有进行中的借阅
    active_borrows = db.execute("""
        SELECT br.*, u.name AS user_name, b.title AS book_title
        FROM borrow_records br
        JOIN users u ON br.user_id = u.id
        JOIN books b ON br.book_id = b.id
        WHERE br.status = 'borrowed'
        ORDER BY br.due_date
    """).fetchall()

    today = datetime.now().strftime('%Y-%m-%d')
    overdue_list = []
    for b in active_borrows:
        if b['due_date'] < today:
            days = (datetime.strptime(today, '%Y-%m-%d') - datetime.strptime(b['due_date'], '%Y-%m-%d')).days
            overdue_list.append({**dict(b), 'overdue_days': days})

    return render_template('staff_dashboard.html',
        active_borrows=active_borrows, overdue_list=overdue_list, today=today)

@app.route('/staff/borrow', methods=['GET', 'POST'])
@login_required
@role_required('staff')
def staff_borrow():
    db = get_db()
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        book_id = request.form.get('book_id', '').strip()
        if not username or not book_id:
            flash('请输入读者用户名和选择图书', 'danger')
            return redirect(url_for('staff_borrow'))
        # 查找读者
        reader = db.execute(
            "SELECT * FROM users WHERE username=? AND role='reader'", (username,)
        ).fetchone()
        if not reader:
            flash('找不到该读者', 'danger')
            return redirect(url_for('staff_borrow'))
        if reader['status'] == 'inactive':
            flash('该读者账号已被禁用', 'danger')
            return redirect(url_for('staff_borrow'))
        # 查找图书
        book = db.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
        if not book:
            flash('图书不存在', 'danger')
            return redirect(url_for('staff_borrow'))
        if book['status'] == 'borrowed':
            flash('该图书已被借出', 'warning')
            return redirect(url_for('staff_borrow'))
        # 借书
        today = datetime.now().strftime('%Y-%m-%d')
        due_date = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
        db.execute(
            "INSERT INTO borrow_records (user_id, book_id, borrow_date, due_date) VALUES (?, ?, ?, ?)",
            (reader['id'], book_id, today, due_date)
        )
        db.execute("UPDATE books SET status='borrowed' WHERE id=?", (book_id,))
        db.commit()
        flash(f'借书成功！读者：{reader["name"]}，应还日期：{due_date}', 'success')
        return redirect(url_for('staff_dashboard'))

    available_books = db.execute(
        "SELECT * FROM books WHERE status='available' ORDER BY id"
    ).fetchall()
    return render_template('staff_borrow.html', books=available_books)

@app.route('/staff/return', methods=['GET', 'POST'])
@login_required
@role_required('staff')
def staff_return():
    db = get_db()
    if request.method == 'POST':
        record_id = request.form.get('record_id', '').strip()
        if not record_id:
            flash('请选择借阅记录', 'danger')
            return redirect(url_for('staff_return'))
        record = db.execute(
            "SELECT * FROM borrow_records WHERE id=? AND status='borrowed'", (record_id,)
        ).fetchone()
        if not record:
            flash('找不到该借阅记录', 'danger')
            return redirect(url_for('staff_return'))
        today = datetime.now().strftime('%Y-%m-%d')
        fine = 0.0
        if today > record['due_date']:
            days = (datetime.strptime(today, '%Y-%m-%d') - datetime.strptime(record['due_date'], '%Y-%m-%d')).days
            fine = float(days)
        db.execute(
            "UPDATE borrow_records SET return_date=?, fine=?, status='returned' WHERE id=?",
            (today, fine, record_id)
        )
        db.execute("UPDATE books SET status='available' WHERE id=?", (record['book_id'],))
        db.commit()
        if fine > 0:
            flash(f'还书成功！超期 {int(fine)} 天，罚款 {fine:.0f} 元', 'warning')
        else:
            flash('还书成功！', 'success')
        return redirect(url_for('staff_dashboard'))

    # 搜索读者
    search = request.args.get('search', '').strip()
    if search:
        records = db.execute("""
            SELECT br.*, u.name AS user_name, u.username, b.title AS book_title
            FROM borrow_records br
            JOIN users u ON br.user_id = u.id
            JOIN books b ON br.book_id = b.id
            WHERE br.status = 'borrowed'
              AND (u.name LIKE ? OR u.username LIKE ?)
            ORDER BY br.due_date
        """, (f'%{search}%', f'%{search}%')).fetchall()
    else:
        records = []

    return render_template('staff_return.html', records=records, search=search)

# ==================== 启动 ====================

# Render 等云平台会自动执行 init_db()（表结构用 IF NOT EXISTS，可安全重复调用）
init_db()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print("=" * 50)
    print("图书借阅管理系统已启动")
    print("管理员: admin / admin123")
    print("工作人员: zhangong / 123456   ligong / 123456")
    print("读者: xiaoming / 123456  (小明)")
    print("      xiaoliang / 123456 (小亮)")
    print("      xiaohong / 123456  (小红)")
    print("=" * 50)
    app.run(debug=False, host='0.0.0.0', port=port)
