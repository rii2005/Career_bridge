from flask import Flask, render_template, redirect, url_for, request, session, flash, jsonify
from flask_mysqldb import MySQL
import bcrypt
import os
from dotenv import load_dotenv
import anthropic
import json


load_dotenv()

app = Flask(__name__)

app.secret_key = os.getenv("SECRET_KEY")
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = os.getenv("MYSQL_PASSWORD")
app.config['MYSQL_DB'] = 'careerbridge_db'
app.config['MYSQL_CURSORCLASS'] = 'DictCursor'

mysql = MySQL(app)
_ai_client = anthropic.Anthropic(
    api_key=os.environ.get("ANTHROPIC_API_KEY")
)

# ==================== MAIN ROUTES ====================

@app.route("/")
@app.route("/home")
@app.route("/home.html")
def home():
    return render_template("home.html")

@app.route("/quiz")
@app.route("/Quiz.html")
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
@app.route("/login.html", methods=['GET', 'POST'])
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
@app.route("/Register_page.html", methods=['GET', 'POST'])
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
@app.route("/dashboard.html")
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




# ==================== SKILL GAP ANALYZER - NEW ROUTES ====================

@app.route("/skill-gap")
@app.route("/skill-gap.html")
def skill_gap():
    """Render skill gap analyzer page"""
    if 'user_email' not in session:
        flash('Please login first!', 'warning')
        return redirect(url_for('login'))
    
    return render_template("skill-gap.html")


@app.route('/api/skill-gap/<int:user_id>', methods=['GET'])
def get_skill_gap(user_id):
    """Get complete skill gap analysis for a user"""
    try:
        cur = mysql.connection.cursor()
        
        # Get user's matched career
        cur.execute("SELECT top_career, quiz_score FROM users WHERE id = %s", (user_id,))
        user_data = cur.fetchone()
        
        if not user_data:
            cur.close()
            return jsonify({'success': False, 'message': 'User not found'}), 404
        
        career_name = user_data.get('top_career', 'UX Designer')
        quiz_score = user_data.get('quiz_score', 0)
        
        # Get required skills for the career
        cur.execute("""
            SELECT skill_name, skill_category, priority, total_levels, description 
            FROM skills_required 
            WHERE career_name = %s
        """, (career_name,))
        required_skills = cur.fetchall()
        
        # Get user's current skills
        cur.execute("""
            SELECT skill_name, current_level 
            FROM user_skills 
            WHERE user_id = %s
        """, (user_id,))
        user_skills_data = cur.fetchall()
        user_skills = {row['skill_name']: row['current_level'] for row in user_skills_data}
        
        # Calculate skill analysis
        skill_analysis = []
        total_progress = 0
        completed_skills = 0
        total_gap = 0
        
        for skill in required_skills:
            current = user_skills.get(skill['skill_name'], 0)
            required = skill['total_levels']
            progress_percent = (current / required) * 100
            total_progress += progress_percent
            gap = required - current
            total_gap += gap
            
            if current == required:
                completed_skills += 1
            
            skill_analysis.append({
                'skill_name': skill['skill_name'],
                'category': skill['skill_category'],
                'priority': skill['priority'],
                'current_level': current,
                'required_level': required,
                'progress_percent': round(progress_percent, 1),
                'gap': gap,
                'description': skill.get('description', '')
            })
        
        overall_progress = total_progress / len(required_skills) if required_skills else 0
        estimated_weeks = min(total_gap * 2, 12)  # 2 weeks per skill level, max 12 weeks
        
        # Generate action plan
        action_plan = generate_action_plan(career_name)
        
        # Get recommended courses
        cur.execute("""
            SELECT id, title, provider, duration, rating, enrolled 
            FROM courses 
            WHERE career_category = %s 
            LIMIT 3
        """, (career_name,))
        recommended_courses = cur.fetchall()
        
        cur.close()
        
        return jsonify({
            'success': True,
            'career': career_name,
            'quiz_score': quiz_score,
            'overall_progress': round(overall_progress, 1),
            'completed_skills': completed_skills,
            'total_skills': len(required_skills),
            'remaining_skills': len(required_skills) - completed_skills,
            'estimated_weeks': estimated_weeks,
            'skills': skill_analysis,
            'action_plan': action_plan,
            'recommended_courses': recommended_courses
        })
    
    except Exception as e:
        print(f"Error in skill gap: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500


def generate_action_plan(career_name):
    """Generate 12-week action plan based on career"""
    action_plans = {
        'UX Designer': [
            {'weeks': 'Week 1-2', 'title': 'Design Fundamentals', 'tasks': ['Complete "UI/UX Design with Figma" course', 'Practice 5 design exercises daily']},
            {'weeks': 'Week 3-4', 'title': 'User Research', 'tasks': ['Learn user research methodologies', 'Conduct 3 user interviews (practice)']},
            {'weeks': 'Week 5-6', 'title': 'Prototyping Mastery', 'tasks': ['Advanced prototyping techniques', 'Build 2 interactive prototypes']},
            {'weeks': 'Week 7-8', 'title': 'Portfolio Building', 'tasks': ['Create 3 case studies', 'Design your portfolio website']},
            {'weeks': 'Week 9-10', 'title': 'Real Projects', 'tasks': ['Contribute to open-source designs', 'Take on freelance projects']},
            {'weeks': 'Week 11-12', 'title': 'Job Preparation', 'tasks': ['Mock interviews & portfolio reviews', 'Apply to 10+ UX Designer positions']}
        ],
        'Digital Marketer': [
            {'weeks': 'Week 1-2', 'title': 'SEO Basics', 'tasks': ['Complete SEO fundamentals course', 'Optimize 3 practice websites']},
            {'weeks': 'Week 3-4', 'title': 'Social Media Marketing', 'tasks': ['Learn platform-specific strategies', 'Create 10 sample campaigns']},
            {'weeks': 'Week 5-6', 'title': 'Content Marketing', 'tasks': ['Content writing course', 'Write 15 blog posts']},
            {'weeks': 'Week 7-8', 'title': 'Analytics & Data', 'tasks': ['Google Analytics certification', 'Analyze 5 real campaigns']},
            {'weeks': 'Week 9-10', 'title': 'Paid Advertising', 'tasks': ['Google Ads & Facebook Ads courses', 'Create 5 ad campaigns']},
            {'weeks': 'Week 11-12', 'title': 'Portfolio & Jobs', 'tasks': ['Build marketing portfolio', 'Apply to 10+ positions']}
        ],
        'Product Manager': [
            {'weeks': 'Week 1-2', 'title': 'Product Fundamentals', 'tasks': ['Product management basics course', 'Study 5 product case studies']},
            {'weeks': 'Week 3-4', 'title': 'Agile & Scrum', 'tasks': ['Scrum certification', 'Practice with project management tools']},
            {'weeks': 'Week 5-6', 'title': 'User Research', 'tasks': ['Customer development course', 'Conduct 10 user interviews']},
            {'weeks': 'Week 7-8', 'title': 'Data & Metrics', 'tasks': ['Product analytics course', 'Define KPIs for 3 products']},
            {'weeks': 'Week 9-10', 'title': 'Product Strategy', 'tasks': ['Strategy frameworks course', 'Create 2 product roadmaps']},
            {'weeks': 'Week 11-12', 'title': 'Leadership & Jobs', 'tasks': ['Stakeholder management', 'Apply to PM positions']}
        ],
        'Software Developer': [
            {'weeks': 'Week 1-2', 'title': 'Programming Basics', 'tasks': ['Complete Python/Java fundamentals', 'Solve 20 coding problems']},
            {'weeks': 'Week 3-4', 'title': 'Data Structures', 'tasks': ['Learn DSA concepts', 'Implement 10 data structures']},
            {'weeks': 'Week 5-6', 'title': 'Algorithms', 'tasks': ['Study sorting & searching', 'Practice 30 algorithm problems']},
            {'weeks': 'Week 7-8', 'title': 'Web Development', 'tasks': ['Learn HTML/CSS/JavaScript', 'Build 2 web projects']},
            {'weeks': 'Week 9-10', 'title': 'Backend Development', 'tasks': ['Learn Flask/Django or Spring Boot', 'Create REST API']},
            {'weeks': 'Week 11-12', 'title': 'Job Preparation', 'tasks': ['System design basics', 'Apply to developer positions']}
        ],
        'Data Analyst': [
            {'weeks': 'Week 1-2', 'title': 'SQL Mastery', 'tasks': ['Complete SQL course', 'Practice 50 SQL queries']},
            {'weeks': 'Week 3-4', 'title': 'Python for Data', 'tasks': ['Learn Pandas & NumPy', 'Analyze 3 datasets']},
            {'weeks': 'Week 5-6', 'title': 'Data Visualization', 'tasks': ['Master Tableau/Power BI', 'Create 5 dashboards']},
            {'weeks': 'Week 7-8', 'title': 'Statistics', 'tasks': ['Learn statistical concepts', 'Apply to real datasets']},
            {'weeks': 'Week 9-10', 'title': 'Business Analytics', 'tasks': ['Case study analysis', 'Create business reports']},
            {'weeks': 'Week 11-12', 'title': 'Portfolio & Jobs', 'tasks': ['Build analytics portfolio', 'Apply to analyst roles']}
        ]
    }
    
    # Return plan for career or generic plan
    return action_plans.get(career_name, [
        {'weeks': 'Week 1-2', 'title': 'Foundation Skills', 'tasks': ['Learn the basics', 'Practice fundamentals']},
        {'weeks': 'Week 3-4', 'title': 'Intermediate Concepts', 'tasks': ['Advanced learning', 'Build small projects']},
        {'weeks': 'Week 5-6', 'title': 'Practical Application', 'tasks': ['Real-world practice', 'Work on projects']},
        {'weeks': 'Week 7-8', 'title': 'Portfolio Building', 'tasks': ['Create portfolio', 'Showcase your work']},
        {'weeks': 'Week 9-10', 'title': 'Advanced Skills', 'tasks': ['Master advanced topics', 'Build complex projects']},
        {'weeks': 'Week 11-12', 'title': 'Job Preparation', 'tasks': ['Interview prep', 'Apply for positions']}
    ])
    
@app.route("/analyze", methods=["POST"])
def analyze():
    data = request.get_json()

    current = data.get("currentCareer")
    target = data.get("targetCareer")

    return jsonify({
        "compatibilityScore": 78,
        "compatibilityLabel": "Strong Match",
        "summary": f"Transition from {current} to {target} is achievable with focused skill building.",

        "transferableSkills": [
            {"skill": "Communication", "relevance": "Useful for stakeholder coordination"},
            {"skill": "Problem Solving", "relevance": "Helps in analytical tasks"}
        ],

        "skillGaps": [
            {"skill": "Industry Knowledge", "timeToLearn": "3-6 months", "priority": "High"},
            {"skill": "Certification", "timeToLearn": "2 months", "priority": "Medium"}
        ],

        "roadmap": [
            {
                "phase": "Phase 1: Foundation",
                "actions": ["Learn basics", "Take online course"],
                "milestone": "Complete certification"
            },
            {
                "phase": "Phase 2: Practical",
                "actions": ["Build project", "Apply internships"],
                "milestone": "First interview"
            }
        ],

        "certifications": [
            {"name": "Professional Certificate", "provider": "Coursera", "duration": "3 months", "cost": "$49/month", "priority": "High"}
        ],

        "salaryInsight": {
            "currentAvg": "$50,000",
            "targetAvg": "$75,000",
            "growthOutlook": "High demand in next 5 years"
        },

        "quickWins": [
            "Update LinkedIn profile",
            "Start small project"
        ],

        "risks": [
            "Competition is high",
            "Need consistent upskilling"
        ],

        "inspiringClose": "Your transition is possible — stay consistent and focused!"
    })
@app.route('/api/update-skill', methods=['POST'])
def update_skill():
    """Update user's skill level"""
    if 'user_email' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 401
    
    data = request.get_json()
    user_id = session.get('user_id')
    skill_name = data.get('skill_name')
    new_level = data.get('new_level')
    
    if not all([user_id, skill_name, new_level is not None]):
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400
    
    try:
        cur = mysql.connection.cursor()
        
        # Check if skill exists
        cur.execute("""
            SELECT * FROM user_skills 
            WHERE user_id = %s AND skill_name = %s
        """, (user_id, skill_name))
        existing_skill = cur.fetchone()
        
        if existing_skill:
            # Update existing skill
            cur.execute("""
                UPDATE user_skills 
                SET current_level = %s 
                WHERE user_id = %s AND skill_name = %s
            """, (new_level, user_id, skill_name))
        else:
            # Insert new skill
            cur.execute("""
                INSERT INTO user_skills (user_id, skill_name, current_level) 
                VALUES (%s, %s, %s)
            """, (user_id, skill_name, new_level))
        
        mysql.connection.commit()
        cur.close()
        
        return jsonify({'success': True, 'message': 'Skill updated successfully'})
    
    except Exception as e:
        print(f"Error updating skill: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/get-courses/<career_name>', methods=['GET'])
def get_career_courses(career_name):
    """Get recommended courses for a specific career"""
    try:
        cur = mysql.connection.cursor()
        
        cur.execute("""
            SELECT id, title, provider, duration, rating, enrolled 
            FROM courses 
            WHERE career_category = %s
        """, (career_name,))
        
        courses = cur.fetchall()
        cur.close()
        
        return jsonify({'success': True, 'courses': courses})
    
    except Exception as e:
        print(f"Error getting courses: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== OTHER PAGES ====================
@app.route("/career_transaction.html")
def career_transaction():
    return render_template("career_transaction.html")

@app.route('/contact')
@app.route('/contact_us.html')
def contact():
    return render_template('contact_us.html')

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

@app.route("/allcourses")
@app.route("/allcourses.html")
def allcourses():
    return render_template("allcourses.html")

@app.route("/discover_career")
@app.route("/discover_career.html")
def dis_career():
    return render_template("discover_career.html")

@app.route("/forgetpasw")
@app.route("/forget_psw.html")
def for_psw():
    return render_template("forget_psw.html")

@app.route("/career_library")
@app.route("/career_library.html")
def career_library():
    return render_template("career_library.html")

@app.route('/FAQs')
@app.route('/FAQs.html')
def faq():
    return render_template('FAQs.html')


if __name__ == "__main__":
    app.run(debug=True)