from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///servihub.db'
app.secret_key = 'servihub_master_key_final'
db = SQLAlchemy(app)

# ==========================================
# 1. DATABASE MODELS
# ==========================================
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(100))
    role = db.Column(db.String(20))
    profession = db.Column(db.String(50))
    
    wallet_balance = db.Column(db.Integer, default=0) 
    sub_end_date = db.Column(db.DateTime) 
    
    cancel_count = db.Column(db.Integer, default=0)
    total_rating = db.Column(db.Float, default=0.0) 
    jobs_done = db.Column(db.Integer, default=0)    

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    service = db.Column(db.String(100))
    address = db.Column(db.String(200))
    customer_name = db.Column(db.String(100))
    worker_name = db.Column(db.String(100))
    status = db.Column(db.String(50), default="Pending") 
    rating = db.Column(db.Integer) 

# ==========================================
# 2. AUTHENTICATION ROUTES
# ==========================================
@app.route('/')
def index():
    # FIX: Force clear the session when visiting the home page!
    session.clear() 
    return render_template('index.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if 'role' in session: 
        return redirect('/dashboard')
    
    role = request.args.get('role', 'Customer')
    
    if request.method == 'POST':
        submitted_role = request.form.get('role') 
        existing = User.query.filter_by(email=request.form['email']).first()
        
        if existing: 
            return f"Email exists! <a href='/signup?role={submitted_role}'>Try again</a>"
        
        new_user = User(
            name=request.form['name'], 
            email=request.form['email'],
            password=request.form['password'], 
            role=submitted_role,
            profession=request.form.get('profession', 'None')
        )
        db.session.add(new_user)
        db.session.commit()
        
        session['name'] = new_user.name
        session['role'] = new_user.role
        session['profession'] = new_user.profession
        return redirect('/dashboard')
        
    return render_template('signup.html', role=role)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'role' in session: 
        return redirect('/dashboard')
        
    role = request.args.get('role', 'Customer')
    error = None
        
    if request.method == 'POST':
        submitted_role = request.form.get('role')
        user = User.query.filter_by(email=request.form['email'], password=request.form['password']).first()
        
        if user:
            # FIX: Check if the role matches, ignoring uppercase/lowercase differences
            if user.role.lower() != submitted_role.lower():
                error = f"This email belongs to a {user.role}, please go back and select the correct portal."
            else:
                session['name'] = user.name
                session['role'] = user.role
                session['profession'] = user.profession
                return redirect('/dashboard')
        else:
            error = "Wrong credentials!"
            
    return render_template('login.html', role=role, error=error)

# ==========================================
# 3. DASHBOARD LOGIC
# ==========================================
@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if 'name' not in session or 'role' not in session: 
        return redirect('/login')
    
    user = User.query.filter_by(name=session['name']).first()
    if not user:
        session.clear()
        return redirect('/login')

    message = session.pop('message', None)

    # FIX: Use .lower() to ensure capitalization doesn't break the routing
    if session['role'].lower() == 'customer':
        if request.method == 'POST':
            new_booking = Booking(
                service=request.form['service'], 
                address=request.form['address'], 
                customer_name=session['name']
            )
            db.session.add(new_booking)
            db.session.commit()
            session['message'] = "✅ Booking Sent! ₹30 Visit Fee Recorded."
            return redirect('/dashboard')
        
        bookings = Booking.query.filter_by(customer_name=session['name']).all()
        return render_template('customer_dash.html', bookings=bookings, wallet_balance=user.wallet_balance, message=message)
    
    elif session['role'].lower() == 'worker':
        is_active = False
        if user.sub_end_date and user.sub_end_date > datetime.now():
            is_active = True
            
        jobs = Booking.query.filter_by(service=user.profession, status="Pending").all()
        my_tasks = Booking.query.filter_by(worker_name=user.name).all()
        return render_template('worker_dash.html', user=user, jobs=jobs, my_tasks=my_tasks, is_active=is_active, message=message)
        
    else:
        # Fallback if the role is totally broken in the database
        session.clear()
        return "Critical Error: Invalid Role. Please sign up again."

# ==========================================
# 4. WORKER ACTIONS
# ==========================================
@app.route('/subscribe')
def subscribe():
    user = User.query.filter_by(name=session['name']).first()
    if user:
        user.sub_end_date = datetime.now() + timedelta(days=7)
        db.session.commit()
        session['message'] = "✅ Subscription Activated!"
    return redirect('/dashboard')

@app.route('/accept/<int:id>')
def accept_booking(id):
    booking = Booking.query.get(id)
    if booking and booking.status == "Pending":
        booking.status = "Accepted"
        booking.worker_name = session['name']
        db.session.commit()
        session['message'] = "✅ Job Accepted!"
    elif booking and booking.status != "Pending":
        session['message'] = "❌ Too late! Another worker took this job."
    return redirect('/dashboard')

@app.route('/worker_cancel/<int:id>')
def worker_cancel(id):
    booking = Booking.query.get(id)
    worker = User.query.filter_by(name=session['name']).first()
    if booking and worker:
        booking.status = "Pending"
        booking.worker_name = None
        worker.cancel_count += 1
        db.session.commit()
        session['message'] = "⚠️ Job Cancelled. Penalty applied."
    return redirect('/dashboard')

@app.route('/complete_work/<int:id>')
def complete_work(id):
    booking = Booking.query.get(id)
    if booking and booking.worker_name == session['name']:
        booking.status = "Completed"
        db.session.commit()
        session['message'] = "✅ Job marked as Completed! Waiting for Customer rating."
    return redirect('/dashboard')

# ==========================================
# 5. CUSTOMER ACTIONS
# ==========================================
@app.route('/customer_cancel/<int:id>')
def customer_cancel(id):
    booking = Booking.query.get(id)
    user = User.query.filter_by(name=session['name']).first()
    if booking and booking.status == 'Pending' and user:
        user.wallet_balance += 30 
        db.session.delete(booking)
        db.session.commit()
        session['message'] = "❌ Cancelled. ₹30 refunded to your wallet."
    return redirect('/dashboard')

@app.route('/submit_rating/<int:id>', methods=['POST'])
def submit_rating(id):
    booking = Booking.query.get(id)
    rating_val = int(request.form['rating'])
    if booking:
        booking.rating = rating_val
        worker = User.query.filter_by(name=booking.worker_name).first()
        if worker:
            current_total_points = worker.total_rating * worker.jobs_done
            new_total_points = current_total_points + rating_val
            worker.jobs_done += 1
            worker.total_rating = new_total_points / worker.jobs_done
        db.session.commit()
        session['message'] = f"⭐ Thanks for leaving a {rating_val}-Star review!"
    return redirect('/dashboard')

# ==========================================
# 6. LOGOUT & SERVER START
# ==========================================
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

if __name__ == '__main__':
    with app.app_context(): 
        db.create_all()
    app.run(debug=True)