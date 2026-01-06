from flask import Flask, render_template, redirect, url_for, request, session, flash, jsonify
from flask_mysqldb import MySQL
import bcrypt
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)


app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

app.config['MYSQL_HOST'] = os.getenv("DB_HOST")
app.config['MYSQL_USER'] = os.getenv("DB_USER")
app.config['MYSQL_PASSWORD'] = os.getenv("DB_PASSWORD")
app.config['MYSQL_DB'] = os.getenv("DB_NAME")
app.config['MYSQL_CURSORCLASS'] = 'DictCursor'


mysql = MySQL(app)

# ==================== MAIN ROUTES ====================

@app.route("/")
@app.route("/home")
@app.route("/home.html")
def home():
    return render_template("home.html")

@app.route("/quiz")
@app.route("/Quiz.html")  # Added this
def quiz():
    return render_template("Quiz.html")

@app.route("/submit_quiz", methods=['POST'])
def submit_quiz():
    try:
        quiz_data = request.get_json()
        
        session['quiz_score'] = quiz_data.get('quizScore', 0)
        session['quiz_completed'] = True
        session['quiz_data'] = quiz_data
        
        print(f"Quiz submitted - Score: {quiz_data.get('quizScore')}, Top Career: {quiz_data.get('topCareer')}")
        
        return jsonify({
            'status': 'success',
            'redirect': '/register'
        })
    except Exception as e:
        print(f"Error in submit_quiz: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500

@app.route("/login", methods=['GET', 'POST'])
@app.route("/login.html", methods=['GET', 'POST'])  # Added this
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        cur.close()
        
        if user and bcrypt.checkpw(password.encode('utf-8'), user['password'].encode('utf-8')):
            session['user_email'] = user['email']
            session['username'] = user['username']
            session['user_id'] = user['id']
            session['quiz_data'] = {
                'topCareer': user.get('top_career', 'Creative Strategist'),
                'quizScore': user.get('quiz_score', 82),
                'allScores': user.get('all_scores', '{}'),
                'topCareers': user.get('top_careers', '[]')
            }
            
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        
        flash('Invalid email or password', 'error')
        return redirect(url_for('login'))
    
    return render_template("login.html")

@app.route("/register", methods=['GET', 'POST'])
@app.route("/Register_page.html", methods=['GET', 'POST'])  # Added this
def register():
    if request.method == 'POST':
        username = request.form.get('fullname')
        email = request.form.get('email')
        mobile = request.form.get('mobile')
        password = request.form.get('password')
        
        cur = mysql.connection.cursor()
        
        cur.execute("SELECT * FROM users WHERE email = %s", (email,))
        existing_user = cur.fetchone()
        
        if existing_user:
            cur.close()
            return redirect(url_for('register') + '?error=duplicate')
        
        if mobile:
            cur.execute("SELECT * FROM users WHERE mobile = %s", (mobile,))
            existing_mobile = cur.fetchone()
            if existing_mobile:
                cur.close()
                return redirect(url_for('register') + '?error=duplicate')
        
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        quiz_data = session.get('quiz_data', {})
        quiz_score = quiz_data.get('quizScore', 0)
        top_career = quiz_data.get('topCareer', 'Creative Strategist')
        all_scores = str(quiz_data.get('allScores', {}))
        top_careers = str(quiz_data.get('topCareers', []))
        
        cur.execute("""
            INSERT INTO users (username, email, mobile, password, quiz_score, top_career, all_scores, top_careers)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (username, email, mobile, hashed_password, quiz_score, top_career, all_scores, top_careers))
        
        mysql.connection.commit()
        user_id = cur.lastrowid
        cur.close()
        
        session['user_email'] = email
        session['username'] = username
        session['user_id'] = user_id
        
        flash('Registration successful!', 'success')
        return redirect(url_for('dashboard'))
    
    if not session.get('quiz_completed'):
        flash('Please complete the quiz first!', 'warning')
        return redirect(url_for('home'))
    
    return render_template("Register_page.html")

@app.route("/dashboard")
@app.route("/dashboard.html")  # Added this
def dashboard():
    if 'user_email' not in session:
        flash('Please login first!', 'warning')
        return redirect(url_for('login'))
    
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM users WHERE id = %s", (session.get('user_id'),))
    user_data = cur.fetchone()
    cur.close()
    
    if not user_data:
        flash('User not found!', 'error')
        return redirect(url_for('login'))
    
    quiz_data = session.get('quiz_data', {})
    if not quiz_data:
        quiz_data = {
            'topCareer': user_data.get('top_career', 'Creative Strategist'),
            'quizScore': user_data.get('quiz_score', 82),
            'allScores': user_data.get('all_scores', '{}'),
            'topCareers': user_data.get('top_careers', '[]')
        }
    
    return render_template("dashboard.html", 
                         username=session.get('username'),
                         user=user_data,
                         quiz_data=quiz_data)

# ==================== API ENDPOINTS ====================

@app.route("/update_profile", methods=['POST'])
def update_profile():
    if 'user_email' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 401
    
    new_name = request.form.get('name')
    new_email = request.form.get('email')
    user_id = session.get('user_id')
    
    cur = mysql.connection.cursor()
    
    cur.execute("SELECT * FROM users WHERE email = %s AND id != %s", (new_email, user_id))
    existing_email = cur.fetchone()
    
    if existing_email:
        cur.close()
        return jsonify({'success': False, 'message': 'Email already in use'})
    
    cur.execute("""
        UPDATE users 
        SET username = %s, email = %s 
        WHERE id = %s
    """, (new_name, new_email, user_id))
    
    mysql.connection.commit()
    cur.close()
    
    session['username'] = new_name
    session['user_email'] = new_email
    
    return jsonify({'success': True, 'message': 'Profile updated successfully'})

@app.route("/change_password", methods=['POST'])
def change_password():
    if 'user_email' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 401
    
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    user_id = session.get('user_id')
    
    cur = mysql.connection.cursor()
    cur.execute("SELECT password FROM users WHERE id = %s", (user_id,))
    user = cur.fetchone()
    
    if not user:
        cur.close()
        return jsonify({'success': False, 'message': 'User not found'})
    
    if not bcrypt.checkpw(current_password.encode('utf-8'), user['password'].encode('utf-8')):
        cur.close()
        return jsonify({'success': False, 'message': 'Current password is incorrect'})
    
    hashed_password = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt())
    
    cur.execute("UPDATE users SET password = %s WHERE id = %s", (hashed_password, user_id))
    mysql.connection.commit()
    cur.close()
    
    return jsonify({'success': True, 'message': 'Password changed successfully'})

@app.route("/toggle_save_course", methods=['POST'])
def toggle_save_course():
    if 'user_email' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 401
    
    course_id = request.form.get('course_id')
    action = request.form.get('action')
    user_id = session.get('user_id')
    
    cur = mysql.connection.cursor()
    
    if action == 'save':
        cur.execute("SELECT * FROM saved_courses WHERE user_id = %s AND course_id = %s", (user_id, course_id))
        if not cur.fetchone():
            cur.execute("INSERT INTO saved_courses (user_id, course_id) VALUES (%s, %s)", (user_id, course_id))
    else:
        cur.execute("DELETE FROM saved_courses WHERE user_id = %s AND course_id = %s", (user_id, course_id))
    
    mysql.connection.commit()
    
    cur.execute("SELECT COUNT(*) as count FROM saved_courses WHERE user_id = %s", (user_id,))
    result = cur.fetchone()
    saved_count = result['count'] if result else 0
    
    cur.close()
    
    return jsonify({'success': True, 'saved_count': saved_count})

@app.route("/get_saved_courses", methods=['GET'])
def get_saved_courses():
    if 'user_email' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 401
    
    user_id = session.get('user_id')
    
    cur = mysql.connection.cursor()
    cur.execute("SELECT course_id FROM saved_courses WHERE user_id = %s", (user_id,))
    saved_courses = cur.fetchall()
    cur.close()
    
    course_ids = [str(course['course_id']) for course in saved_courses]
    
    return jsonify({'success': True, 'saved_courses': course_ids})

@app.route("/logout")
def logout():
    session.clear()
    flash('Logged out successfully!', 'success')
    return redirect(url_for('home'))

# ==================== OTHER PAGES ====================

@app.route('/findcareer')
@app.route('/findcareer.html')
def find_career():
    return render_template('findcareer.html')

@app.route("/results")
@app.route("/results.html")
def result():
    return render_template("results.html")

@app.route("/courses")
@app.route("/courses.html")
def courses():
    return render_template("courses.html")

@app.route("/discover_career")
@app.route("/discover_career.html")
def dis_career():
    return render_template("discover_career.html")

@app.route("/career_library")
@app.route("/career_library.html")
def career_lib():
    return render_template("career_library.html")

if __name__ == "__main__":
    app.run(debug=True)