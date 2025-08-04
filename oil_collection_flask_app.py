from flask import Flask, request, redirect, url_for, session, send_file, render_template_string
import sqlite3, csv, os
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'secretkey'
DB = 'oil_collection.db'

# === Embedded HTML Templates ===
login_html = '''<!DOCTYPE html>
<html><head><title>Login</title><link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css"></head>
<body class="container mt-5"><h2>Login</h2>
<form method="POST">
  <input class="form-control mb-3" name="username" placeholder="Username" required>
  <input class="form-control mb-3" type="password" name="password" placeholder="Password" required>
  <button class="btn btn-primary">Login</button>
</form></body></html>'''

index_html = '''<!DOCTYPE html>
<html><head><title>Dashboard</title><link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
<style>.overdue{background:#f8d7da}.upcoming{background:#fff3cd}</style></head>
<body class="container mt-4">
<h3>Welcome, {{username}} ({{role}})</h3>
<a href="/logout" class="btn btn-danger btn-sm mb-3">Logout</a>
{% if role=='admin' %}<a href="/restaurants" class="btn btn-secondary mb-3">Manage Restaurants</a>
<a href="/drivers" class="btn btn-info mb-3">Manage Drivers</a>
<a href="/report" class="btn btn-warning mb-3">Generate Report</a>{% endif %}
{% if role=='driver' %}<a href="/add_pickup" class="btn btn-success mb-3">Log Pickup</a>{% endif %}
<h2>Your Pickup Schedule</h2>
<table class="table table-bordered table-striped"><thead><tr><th>Restaurant</th><th>Address</th><th>Last Pickup</th><th>Quantity</th><th>Driver</th><th>Next Pickup</th></tr></thead>
<tbody>{% for row in schedule %}<tr class="{% if row[6] < current_date %}overdue{% elif row[6] <= alert_date %}upcoming{% endif %}">
<td>{{row[1]}}</td><td>{{row[2]}}</td><td>{{row[3]}}</td><td>{{row[4]}}</td><td>{{row[5]}}</td><td>{{row[6]}}</td></tr>{% endfor %}</tbody></table>
</body></html>'''

restaurants_html = '''<!DOCTYPE html>
<html><head><title>Restaurants</title><link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css"></head>
<body class="container mt-4"><h2>Restaurant Management</h2>
<a href="/" class="btn btn-secondary mb-3">Back to Dashboard</a>
<table class="table table-bordered"><thead><tr><th>ID</th><th>Name</th><th>Address</th><th>Contact</th><th>Frequency</th><th>Notes</th></tr></thead>
<tbody>{% for r in restaurants %}<tr><td>{{r[0]}}</td><td>{{r[1]}}</td><td>{{r[2]}}, {{r[3]}}, {{r[4]}}</td><td>{{r[5]}}</td><td>{{r[6]}}</td><td>{{r[7]}}</td></tr>{% endfor %}</tbody></table>
<h3>Add New Restaurant</h3>
<form method="POST">
<input class="form-control mb-2" name="name" placeholder="Name" required>
<input class="form-control mb-2" name="address" placeholder="Street" required>
<input class="form-control mb-2" name="city" placeholder="City" required>
<input class="form-control mb-2" name="state" placeholder="State" required>
<input class="form-control mb-2" name="contact" placeholder="Contact" required>
<input class="form-control mb-2" type="number" name="frequency" placeholder="Frequency (days)" required>
<input class="form-control mb-2" name="notes" placeholder="Notes">
<button class="btn btn-primary">Add</button></form></body></html>'''

drivers_html = '''<!DOCTYPE html>
<html><head><title>Drivers</title><link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css"></head>
<body class="container mt-4"><h2>Driver Management</h2>
<a href="/" class="btn btn-secondary mb-3">Back to Dashboard</a>
<table class="table table-bordered"><thead><tr><th>ID</th><th>Username</th><th>Role</th></tr></thead>
<tbody>{% for u in users %}<tr><td>{{u[0]}}</td><td>{{u[1]}}</td><td>{{u[2]}}</td></tr>{% endfor %}</tbody></table>
<h3>Add Driver</h3>
<form method="POST"><input class="form-control mb-2" name="username" placeholder="Username" required>
<input class="form-control mb-2" type="password" name="password" placeholder="Password" required>
<button class="btn btn-primary">Add</button></form></body></html>'''

add_pickup_html = '''<!DOCTYPE html>
<html><head><title>Log Pickup</title><link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css"></head>
<body class="container mt-4"><h2>Log Pickup</h2>
<a href="/" class="btn btn-secondary mb-3">Back</a>
<form method="POST">
<select name="restaurant_id" class="form-control mb-2">{% for r in restaurants %}<option value="{{r[0]}}">{{r[1]}}</option>{% endfor %}</select>
<input type="date" name="pickup_date" class="form-control mb-2" required>
<input type="number" name="quantity" class="form-control mb-2" required placeholder="Gallons">
<input type="text" name="notes" class="form-control mb-2" placeholder="Notes">
<button class="btn btn-success">Submit</button></form></body></html>'''

report_html = '''<!DOCTYPE html>
<html><head><title>Generate Report</title><link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css"></head>
<body class="container mt-4"><h2>End-of-Month Report</h2>
<a href="/" class="btn btn-secondary mb-3">Back</a>
<form method="POST"><input type="number" name="month" min="1" max="12" class="form-control mb-2" required>
<input type="number" name="year" min="2023" class="form-control mb-2" required>
<button class="btn btn-warning">Generate</button></form></body></html>'''

# === Database and Utility Functions ===
def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, role TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS restaurants (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, address TEXT, city TEXT, state TEXT, contact TEXT, frequency_days INTEGER, notes TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS pickups (id INTEGER PRIMARY KEY AUTOINCREMENT, restaurant_id INTEGER, pickup_date TEXT, quantity INTEGER, driver_id INTEGER, notes TEXT)''')
    conn.commit(); conn.close()

def query(sql, params=(), fetch=True):
    conn = sqlite3.connect(DB); c = conn.cursor(); c.execute(sql, params)
    data = c.fetchall() if fetch else None; conn.commit(); conn.close(); return data

# === Routes ===
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        u = query('SELECT * FROM users WHERE username=?',(request.form['username'],))
        if u and check_password_hash(u[0][2], request.form['password']):
            session['user_id']=u[0][0]; session['username']=u[0][1]; session['role']=u[0][3]
            return redirect(url_for('index'))
        return "Invalid login"
    return render_template_string(login_html)

@app.route('/logout')
def logout():
    session.clear(); return redirect(url_for('login'))

@app.route('/')
def index():
    if 'user_id' not in session: return redirect(url_for('login'))
    uid=session['user_id']; role=session['role']
    sql='''SELECT p.id,r.name,r.address||', '||r.city||', '||r.state,p.pickup_date,p.quantity,
           (SELECT username FROM users WHERE id=p.driver_id),
           DATE(p.pickup_date,'+'||r.frequency_days||' day') FROM pickups p JOIN restaurants r ON p.restaurant_id=r.id'''
    rows=query(sql+' WHERE p.driver_id=? ORDER BY p.pickup_date DESC',(uid,)) if role=='driver' else query(sql+' ORDER BY p.pickup_date DESC')
    return render_template_string(index_html, schedule=rows, username=session['username'], role=role,
                                  current_date=datetime.now().strftime("%Y-%m-%d"),
                                  alert_date=(datetime.now()+timedelta(days=3)).strftime("%Y-%m-%d"))

@app.route('/restaurants', methods=['GET','POST'])
def restaurants():
    if 'user_id' not in session or session['role']!='admin': return redirect(url_for('login'))
    if request.method=='POST':
        query('INSERT INTO restaurants (name,address,city,state,contact,frequency_days,notes) VALUES (?,?,?,?,?,?,?)',
              (request.form['name'],request.form['address'],request.form['city'],request.form['state'],request.form['contact'],request.form['frequency'],request.form['notes']),fetch=False)
        return redirect(url_for('restaurants'))
    return render_template_string(restaurants_html, restaurants=query('SELECT * FROM restaurants'))

@app.route('/drivers', methods=['GET','POST'])
def drivers():
    if 'user_id' not in session or session['role']!='admin': return redirect(url_for('login'))
    if request.method=='POST':
        query('INSERT INTO users (username,password,role) VALUES (?,?,?)',(request.form['username'],generate_password_hash(request.form['password']),'driver'),fetch=False)
        return redirect(url_for('drivers'))
    return render_template_string(drivers_html, users=query('SELECT id,username,role FROM users'))

@app.route('/add_pickup', methods=['GET','POST'])
def add_pickup():
    if 'user_id' not in session: return redirect(url_for('login'))
    if request.method=='POST':
        query('INSERT INTO pickups (restaurant_id,pickup_date,quantity,driver_id,notes) VALUES (?,?,?,?,?)',
              (request.form['restaurant_id'],request.form['pickup_date'],request.form['quantity'],session['user_id'],request.form['notes']),fetch=False)
        return redirect(url_for('index'))
    return render_template_string(add_pickup_html, restaurants=query('SELECT id,name FROM restaurants'))

@app.route('/report', methods=['GET','POST'])
def report():
    if 'user_id' not in session or session['role']!='admin': return redirect(url_for('login'))
    if request.method=='POST':
        m=str(request.form['month']).zfill(2); y=request.form['year']; fname=f'report_{m}_{y}.csv'
        rows=query('''SELECT r.name,p.pickup_date,(SELECT username FROM users WHERE id=p.driver_id),r.city,r.state,r.address,SUM(p.quantity)
                      FROM pickups p JOIN restaurants r ON p.restaurant_id=r.id
                      WHERE strftime('%m',p.pickup_date)=? AND strftime('%Y',p.pickup_date)=? GROUP BY r.name,p.pickup_date,p.driver_id''',(m,y))
        with open(fname,'w',newline='') as f: csv.writer(f).writerows([['Restaurant','Date','Driver','City','State','Street','Gallons']]+rows)
        return send_file(fname,as_attachment=True)
    return render_template_string(report_html)

if __name__=='__main__':
    init_db()
    if not query('SELECT * FROM users WHERE username="admin"'):
        query('INSERT INTO users (username,password,role) VALUES (?,?,?)',('admin',generate_password_hash('admin123'),'admin'),fetch=False)
    app.run(host='0.0.0.0',port=5000,debug=True)
