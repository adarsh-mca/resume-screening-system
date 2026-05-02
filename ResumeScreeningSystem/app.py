import os
import sqlite3
from flask import Flask, render_template, request, redirect, session, url_for
from PyPDF2 import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = Flask(__name__)
app.secret_key = 'secret123'
app.config['UPLOAD_FOLDER'] = '/tmp'


os.makedirs('uploads', exist_ok=True)

# ---------------- DATABASE ----------------
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            email TEXT,
            password TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            score REAL,
            email TEXT
        )
    ''')

    conn.commit()
    conn.close()

init_db()

# ---------------- PDF TEXT ----------------
def extract_text(filepath):
    text = ""
    reader = PdfReader(filepath)
    for page in reader.pages:
        text += page.extract_text() or ""
    return text.lower()

# ---------------- AI SIMILARITY ----------------
def calculate_similarity(resume_text, job_desc):
    documents = [resume_text, job_desc]
    tfidf = TfidfVectorizer(stop_words='english')
    tfidf_matrix = tfidf.fit_transform(documents)
    similarity = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])
    return round(similarity[0][0] * 100, 2)

# ---------------- REGISTER ----------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']

        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                  (username, email, password))
        conn.commit()
        conn.close()

        return redirect(url_for('login'))

    return render_template('register.html')

# ---------------- LOGIN ----------------
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':

        role = request.form['role']

        # USER LOGIN
        if role == "user":
            username = request.form['username']
            password = request.form['password']

            conn = sqlite3.connect('database.db')
            c = conn.cursor()

            c.execute("SELECT * FROM users WHERE LOWER(username)=LOWER(?)", (username,))
            user = c.fetchone()
            conn.close()

            if user and user[3] == password:
                session['user'] = user[1]
                session['email'] = user[2]
                return redirect(url_for('dashboard'))
            else:
                return "Invalid User Login"

        # ADMIN LOGIN
        elif role == "admin":
            return redirect(url_for('admin'))

    return render_template('login.html')

# ---------------- USER DASHBOARD ----------------
@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect(url_for('login'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM resumes WHERE email=?", (session['email'],))
    count = c.fetchone()[0]
    conn.close()

    return render_template('dashboard.html', count=count)

# ---------------- UPLOAD ----------------
@app.route('/upload', methods=['POST'])
def upload():
    if 'user' not in session:
        return redirect(url_for('login'))

    job_desc = request.form.get('job_desc', '')
    files = request.files.getlist('resumes')

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    results = []  # ✅ for results page

    for file in files:
        if file.filename == '':
            continue

        filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
        file.save(filepath)

        text = extract_text(filepath)
        score = calculate_similarity(text, job_desc)

        # Save to database
        c.execute("INSERT INTO resumes (filename, score, email) VALUES (?, ?, ?)",
                  (file.filename, score, session['email']))

        # Store for results page
        results.append({
            "filename": file.filename,
            "score": score
        })

    conn.commit()
    conn.close()

    # Save in session
    session['results'] = results

    # Redirect to results page
    return redirect(url_for('results'))

# ---------------- RESULTS PAGE ----------------
@app.route('/results')
def results():
    if 'user' not in session:
        return redirect(url_for('login'))

    data = session.get('results', [])
    return render_template('results.html', results=data)

# ---------------- ADMIN LOGIN ----------------
@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if request.method == 'POST':
        admin_password = request.form['admin_password']

        if admin_password == "batham24":
            session['admin'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            return "Invalid Admin Password"

    return render_template('admin_login.html')

# ---------------- ADMIN DASHBOARD ----------------
@app.route('/admin/dashboard')
def admin_dashboard():
    if 'admin' not in session:
        return redirect(url_for('admin'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM resumes ORDER BY score DESC")
    data = c.fetchall()
    conn.close()

    # Graph data
    labels = [row[1] for row in data]
    scores = [row[2] for row in data]

    return render_template('admin_dashboard.html',
                           data=data,
                           labels=labels,
                           scores=scores)

# ---------------- LOGOUT ----------------
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run()

