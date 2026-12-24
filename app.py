from flask import Flask, render_template, request, redirect, url_for, flash, session
from functools import wraps
from database import get_connection, create_tables

app = Flask(__name__)
print("PROJECT PATH:", app.root_path)
print("TEMPLATE PATH:", app.template_folder)
app.secret_key = "student_result_secret"

create_tables()
from werkzeug.security import generate_password_hash, check_password_hash

# LOGIN REQUIRED DECORATOR

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "admin" not in session:
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


# HOME PAGE

@app.route("/")
def home():
    return render_template("index.html")


# ADMIN LOGIN

@app.route("/login", methods=["GET", "POST"])
def login():

    error = None

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if username == "admin" and password == "admin123":

            session.clear()
            session["admin"] = username

            return redirect(url_for("dashboard"))

        else:
            error = "Invalid username or password!"

    return render_template("login.html", error=error)
# STUDENT LOGIN

@app.route("/student_login", methods=["GET", "POST"])
def student_login():

    error = None

    if request.method == "POST":

        roll_no = request.form.get("roll_no", "").strip()
        date_of_birth = request.form.get("date_of_birth", "").strip()

        conn = get_connection()

        student = conn.execute("""
            SELECT * FROM students
            WHERE roll_no = ? AND date_of_birth = ?
        """, (roll_no, date_of_birth)).fetchone()

        conn.close()

        if student:
            session.clear()
            session["student_id"] = student["id"]
            return redirect(url_for("student_dashboard"))

        error = "Invalid Hall Ticket Number or Date of Birth!"

    return render_template("student_login.html", error=error)
# PUBLIC RESULTS

@app.route("/public_results", methods=["GET", "POST"])
def public_results():

    error = None

    if request.method == "POST":

        roll_no = request.form.get("roll_no", "").strip()
        date_of_birth = request.form.get("date_of_birth", "").strip()

        conn = get_connection()

        student = conn.execute(
            """
            SELECT * FROM students
            WHERE roll_no = ? AND date_of_birth = ?
            """,
            (roll_no, date_of_birth)
        ).fetchone()

        conn.close()

        if student:
            session.clear()
            session["student_id"] = student["id"]

            return redirect(
                url_for("student_result", student_id=student["id"])
            )

        else:
            error = "Invalid Hall Ticket Number or Date of Birth!"

    return render_template(
        "public_results.html",
        error=error
    )

# STUDENT DASHBOARD

@app.route("/student_dashboard")
def student_dashboard():

    if "student_id" not in session:
        return redirect(url_for("student_login"))

    conn = get_connection()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (session["student_id"],)
    ).fetchone()

    conn.close()

    if student is None:
        session.clear()
        return redirect(url_for("student_login"))

    return render_template(
        "student_dashboard.html",
        student=student
    )


# STUDENT LOGOUT

@app.route("/student_logout")
def student_logout():
    session.clear()
    return redirect(url_for("home"))

# FACULTY LOGIN

@app.route("/faculty_login", methods=["GET", "POST"])
def faculty_login():

    error = None

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_connection()

        faculty = conn.execute(
            "SELECT * FROM faculty WHERE username = ?",
            (username,)
        ).fetchone()

        conn.close()

        if faculty is not None:
            if check_password_hash(
                faculty["password_hash"], password
            ):
                session.clear()
                session["faculty_id"] = faculty["id"]

                return redirect(url_for("faculty_dashboard"))

        error = "Invalid username or password!"

    return render_template(
        "faculty_login.html",
        error=error
    )

# FACULTY DASHBOARD

@app.route("/faculty_dashboard")
def faculty_dashboard():

    if "faculty_id" not in session:
        return redirect(url_for("faculty_login"))

    conn = get_connection()

    faculty = conn.execute(
        "SELECT * FROM faculty WHERE id = ?",
        (session["faculty_id"],)
    ).fetchone()

    if faculty is None:
        conn.close()
        session.clear()
        return redirect(url_for("faculty_login"))

    subjects = conn.execute("""
        SELECT DISTINCT subjects.*
        FROM subjects
        JOIN faculty_subjects
            ON subjects.id = faculty_subjects.subject_id
        WHERE faculty_subjects.faculty_id = ?
        ORDER BY subjects.subject_name
    """, (session["faculty_id"],)).fetchall()

    conn.close()

    return render_template(
        "faculty_dashboard.html",
        faculty=faculty,
        subjects=subjects
    )
# FACULTY MARKS ENTRY

@app.route("/faculty_marks/<int:subject_id>", methods=["GET", "POST"])
def faculty_marks(subject_id):

    if "faculty_id" not in session:
        return redirect(url_for("faculty_login"))

    conn = get_connection()

    assigned = conn.execute("""
        SELECT subjects.*
        FROM subjects
        JOIN faculty_subjects
        ON subjects.id = faculty_subjects.subject_id
        WHERE faculty_subjects.faculty_id = ?
        AND subjects.id = ?
    """, (session["faculty_id"], subject_id)).fetchone()

    if assigned is None:
        conn.close()
        return "Subject not assigned to this faculty.", 403

    students = conn.execute(
        "SELECT * FROM students ORDER BY name"
    ).fetchall()

    if request.method == "POST":

        student_id = request.form.get("student_id")

        try:
            marks = float(request.form.get("marks"))
        except (ValueError, TypeError):
            conn.close()
            flash("Please enter valid marks.")
            return redirect(url_for("faculty_marks", subject_id=subject_id))

        student = conn.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if not student or marks < 0 or marks > assigned["max_marks"]:
            conn.close()
            flash("Invalid student or marks.")
            return redirect(url_for("faculty_marks", subject_id=subject_id))

        existing = conn.execute("""
            SELECT id FROM marks
            WHERE student_id = ? AND subject_id = ?
        """, (student_id, subject_id)).fetchone()

        if existing:
            conn.execute("""
                UPDATE marks
                SET marks_obtained = ?
                WHERE student_id = ? AND subject_id = ?
            """, (marks, student_id, subject_id))
        else:
            conn.execute("""
                INSERT INTO marks
                (student_id, subject_id, marks_obtained)
                VALUES (?, ?, ?)
            """, (student_id, subject_id, marks))

        conn.commit()
        conn.close()

        flash("Marks saved successfully!")
        return redirect(url_for("faculty_marks", subject_id=subject_id))

    conn.close()

    return render_template(
        "faculty_marks.html",
        students=students,
        subject=assigned
    )

# FACULTY LOGOUT

@app.route("/faculty_logout")
def faculty_logout():
    session.clear()
    return redirect(url_for("home"))
# ADD FACULTY

@app.route("/add_faculty", methods=["GET", "POST"])
@login_required
def add_faculty():

    error = None

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not name or not username or not password:
            error = "All fields are required."

        else:
            conn = get_connection()

            existing = conn.execute(
                "SELECT id FROM faculty WHERE username = ?",
                (username,)
            ).fetchone()

            if existing:
                error = "Username already exists."

            else:
                password_hash = generate_password_hash(password)

                conn.execute("""
                    INSERT INTO faculty
                    (name, username, password_hash)
                    VALUES (?, ?, ?)
                """, (name, username, password_hash))

                conn.commit()
                conn.close()

                flash("Faculty account created successfully!")
                return redirect(url_for("dashboard"))

            conn.close()

    return render_template("add_faculty.html", error=error)
# ASSIGN SUBJECTS TO FACULTY

@app.route("/assign_subjects", methods=["GET", "POST"])
@login_required
def assign_subjects():

    message = None

    conn = get_connection()

    if request.method == "POST":

        faculty_id = request.form.get("faculty_id")
        subject_id = request.form.get("subject_id")

        if faculty_id and subject_id:

            existing = conn.execute("""
                SELECT id FROM faculty_subjects
                WHERE faculty_id = ? AND subject_id = ?
            """, (faculty_id, subject_id)).fetchone()

            if existing:
                message = "This subject is already assigned to this faculty."

            else:
                conn.execute("""
                    INSERT INTO faculty_subjects
                    (faculty_id, subject_id)
                    VALUES (?, ?)
                """, (faculty_id, subject_id))

                conn.commit()
                message = "Subject assigned successfully!"

    faculty_list = conn.execute(
        "SELECT * FROM faculty ORDER BY name"
    ).fetchall()

    subject_list = conn.execute(
        "SELECT * FROM subjects ORDER BY subject_name"
    ).fetchall()

    conn.close()

    return render_template(
        "assign_subjects.html",
        faculty_list=faculty_list,
        subject_list=subject_list,
        message=message
    )
# FACULTY MANAGEMENT - ADMIN ONLY

@app.route("/faculty")
@login_required
def view_faculty():

    conn = get_connection()

    faculty_list = conn.execute("""
        SELECT id, name, username
        FROM faculty
        ORDER BY name
    """).fetchall()

    allocations = conn.execute("""
        SELECT faculty_subjects.id,
               faculty.name AS faculty_name,
               subjects.subject_code,
               subjects.subject_name
        FROM faculty_subjects
        JOIN faculty ON faculty.id = faculty_subjects.faculty_id
        JOIN subjects ON subjects.id = faculty_subjects.subject_id
        ORDER BY faculty.name, subjects.subject_name
    """).fetchall()

    conn.close()

    return render_template(
        "faculty_management.html",
        faculty_list=faculty_list,
        allocations=allocations
    )


# DELETE FACULTY

@app.route("/delete_faculty/<int:id>", methods=["POST"])
@login_required
def delete_faculty(id):

    conn = get_connection()

    faculty = conn.execute(
        "SELECT id FROM faculty WHERE id = ?",
        (id,)
    ).fetchone()

    if faculty is None:
        conn.close()
        flash("Faculty not found.")
        return redirect(url_for("view_faculty"))

    conn.execute(
        "DELETE FROM faculty_subjects WHERE faculty_id = ?",
        (id,)
    )

    conn.execute(
        "DELETE FROM faculty WHERE id = ?",
        (id,)
    )

    conn.commit()
    conn.close()

    flash("Faculty deleted successfully!")
    return redirect(url_for("view_faculty"))


# REMOVE SUBJECT FROM FACULTY

@app.route("/remove_faculty_subject/<int:id>", methods=["POST"])
@login_required
def remove_faculty_subject(id):

    conn = get_connection()

    allocation = conn.execute(
        "SELECT id FROM faculty_subjects WHERE id = ?",
        (id,)
    ).fetchone()

    if allocation is None:
        conn.close()
        flash("Subject allocation not found.")
        return redirect(url_for("view_faculty"))

    conn.execute(
        "DELETE FROM faculty_subjects WHERE id = ?",
        (id,)
    )

    conn.commit()
    conn.close()

    flash("Subject removed from faculty successfully!")
    return redirect(url_for("view_faculty"))
# ADMIN LOGOUT

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

# CLOSING PAGE

@app.route("/goodbye")
def goodbye():
    return render_template("goodbye.html")


# STUDENT MANAGEMENT
@app.route("/add_student", methods=["POST"])
@login_required
def add_student():

    roll_no = request.form["roll_no"].strip()
    name = request.form["name"].strip()
    father_name = request.form.get("father_name", "").strip()
    date_of_birth = request.form.get("date_of_birth", "").strip()
    course = request.form.get("course", "").strip()
    semester = request.form.get("semester") or None

    if not roll_no or not name or not date_of_birth:
        flash("Roll number, name and Date of Birth are required.")
        return redirect(url_for("view_students"))

    conn = get_connection()

    try:
        conn.execute("""
            INSERT INTO students
            (roll_no, name, father_name, date_of_birth, course, semester)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            roll_no, name, father_name,
            date_of_birth, course, semester
        ))

        conn.commit()
        flash("Student added successfully!")

    except Exception as e:
        flash("Error: " + str(e))

    finally:
        conn.close()

    return redirect(url_for("view_students"))

@app.route("/delete_student/<int:id>")
@login_required
def delete_student(id):

    conn = get_connection()

    conn.execute(
        "DELETE FROM marks WHERE student_id = ?", (id,)
    )

    conn.execute(
        "DELETE FROM students WHERE id = ?", (id,)
    )

    conn.commit()
    conn.close()

    flash("Student deleted successfully!")
    return redirect(url_for("view_students"))


# UPDATE STUDENT

@app.route("/edit_student/<int:id>", methods=["GET", "POST"])
@login_required
def edit_student(id):

    conn = get_connection()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?", (id,)
    ).fetchone()

    if student is None:
        conn.close()
        flash("Student not found.")
        return redirect(url_for("view_students"))

    if request.method == "POST":

        roll_no = request.form["roll_no"].strip()
        name = request.form["name"].strip()
        father_name = request.form.get("father_name", "").strip()
        course = request.form.get("course", "").strip()
        semester = request.form.get("semester") or None
        date_of_birth = request.form.get("date_of_birth", "").strip()

        if not roll_no or not name:
            conn.close()
            flash("Roll number and name are required.")
            return redirect(url_for("edit_student", id=id))

        try:
            conn.execute("""
    UPDATE students
SET roll_no = ?,
    name = ?,
    father_name = ?,
    date_of_birth = ?,
    course = ?,
    semester = ?
WHERE id = ?
""", (roll_no, name, father_name,date_of_birth, course, semester, id))
            conn.commit()
            flash("Student updated successfully!")

        except Exception:
            flash("Error: Roll number may already exist.")

        finally:
            conn.close()

        return redirect(url_for("view_students"))

    conn.close()

    return render_template("edit_student.html", student=student)
# VIEW STUDENTS

@app.route("/students")
@login_required
def view_students():

    search = request.args.get("search", "").strip()

    conn = get_connection()

    students = conn.execute("""
        SELECT * FROM students
        WHERE roll_no LIKE ? OR name LIKE ?
        ORDER BY id DESC
    """, (f"%{search}%", f"%{search}%")).fetchall()

    conn.close()

    return render_template(
        "students.html",
        students=students,
        search=search
    )

# SUBJECT MANAGEMENT

@app.route("/subjects")
@login_required
def view_subjects():

    search = request.args.get("search", "").strip()

    conn = get_connection()

    subjects = conn.execute("""
        SELECT * FROM subjects
        WHERE subject_code LIKE ? OR subject_name LIKE ?
        ORDER BY id DESC
    """, (f"%{search}%", f"%{search}%")).fetchall()

    conn.close()

    return render_template(
        "subjects.html",
        subjects=subjects,
        search=search
    )


@app.route("/add_subject", methods=["POST"])
@login_required
def add_subject():

    subject_code = request.form["subject_code"].strip()
    subject_name = request.form["subject_name"].strip()
    max_marks = request.form.get("max_marks", "100")

    conn = None

    try:
        max_marks = int(max_marks)

        if max_marks <= 0:
            raise ValueError()

        conn = get_connection()

        conn.execute("""
            INSERT INTO subjects
            (subject_code, subject_name, max_marks)
            VALUES (?, ?, ?)
        """, (subject_code, subject_name, max_marks))

        conn.commit()
        flash("Subject added successfully!")

    except Exception:
        flash("Error: Check subject details or duplicate subject code.")

    finally:
        if conn is not None:
            conn.close()

    return redirect(url_for("view_subjects"))


# DELETE SUBJECT - ADMIN ONLY

@app.route("/delete_subject/<int:id>", methods=["POST"])
@login_required
def delete_subject(id):
    conn = get_connection()

    try:
        marks_count = conn.execute(
            "SELECT COUNT(*) FROM marks WHERE subject_id = ?",
            (id,)
        ).fetchone()[0]

        if marks_count > 0:
            flash("Cannot delete: Marks already exist for this subject.")
            return redirect(url_for("view_subjects"))

        conn.execute(
            "DELETE FROM faculty_subjects WHERE subject_id = ?",
            (id,)
        )

        conn.execute(
            "DELETE FROM subjects WHERE id = ?",
            (id,)
        )

        conn.commit()
        flash("Subject deleted successfully!")

    except Exception as e:
        conn.rollback()
        print("Delete Error:", e)
        flash("Subject could not be deleted.")

    finally:
        conn.close()

    return redirect(url_for("view_subjects"))

    # Check whether marks already exist
    marks = conn.execute(
        "SELECT COUNT(*) FROM marks WHERE subject_id = ?",
        (id,)
    ).fetchone()[0]

    if marks > 0:
        conn.close()
        flash("Cannot delete: Marks already exist for this subject.")
        return redirect(url_for("view_subjects"))

    # Remove faculty subject allocations
    conn.execute(
        "DELETE FROM faculty_subjects WHERE subject_id = ?",
        (id,)
    )

    # Delete subject
    conn.execute(
        "DELETE FROM subjects WHERE id = ?",
        (id,)
    )

    conn.commit()
    conn.close()

    flash("Subject deleted successfully!")
    return redirect(url_for("view_subjects"))

# EDIT SUBJECT

@app.route("/edit_subject/<int:id>", methods=["GET", "POST"])
@login_required
def edit_subject(id):

    conn = get_connection()

    subject = conn.execute(
        "SELECT * FROM subjects WHERE id = ?", (id,)
    ).fetchone()

    if subject is None:
        conn.close()
        flash("Subject not found.")
        return redirect(url_for("view_subjects"))

    if request.method == "POST":

        subject_code = request.form["subject_code"].strip()
        subject_name = request.form["subject_name"].strip()

        try:
            max_marks = int(request.form["max_marks"])

            if not subject_code or not subject_name or max_marks <= 0:
                raise ValueError()

            conn.execute("""
                UPDATE subjects
                SET subject_code = ?,
                    subject_name = ?,
                    max_marks = ?
                WHERE id = ?
            """, (subject_code, subject_name, max_marks, id))

            conn.commit()
            flash("Subject updated successfully!")

        except ValueError:
            flash("Please enter valid subject details.")

        except Exception:
            flash("Error: Subject code may already exist.")

        finally:
            conn.close()

        return redirect(url_for("view_subjects"))

    conn.close()

    return render_template("edit_subject.html", subject=subject)


# MARKS MANAGEMENT


@app.route("/marks")
@login_required
def view_marks():

    conn = get_connection()

    students = conn.execute("""
        SELECT * FROM students
        ORDER BY name
    """).fetchall()

    conn.close()

    return render_template(
        "marks_students.html",
        students=students
    )
@app.route("/student_marks/<int:student_id>")
@login_required
def student_marks(student_id):

    conn = get_connection()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (student_id,)
    ).fetchone()

    if student is None:
        conn.close()
        flash("Student not found!")
        return redirect(url_for("view_marks"))

    marks = conn.execute("""
        SELECT subjects.subject_name,
               subjects.max_marks,
               marks.id AS mark_id,
               marks.marks_obtained
        FROM subjects
        LEFT JOIN marks
        ON subjects.id = marks.subject_id
        AND marks.student_id = ?
        ORDER BY subjects.subject_name
    """, (student_id,)).fetchall()

    conn.close()

    return render_template(
        "student_marks.html",
        student=student,
        marks=marks
    )

@app.route("/add_marks", methods=["POST"])
@login_required
def add_marks():

    student_id = request.form.get("student_id")
    subject_id = request.form.get("subject_id")

    conn = None

    try:
        marks_obtained = float(request.form.get("marks_obtained"))
        conn = get_connection()

        subject = conn.execute(
            "SELECT max_marks FROM subjects WHERE id = ?",
            (subject_id,)
        ).fetchone()

        student = conn.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if not student or not subject:
            flash("Please select a valid student and subject.")

        elif marks_obtained < 0 or marks_obtained > subject["max_marks"]:
            flash("Marks must be between 0 and maximum marks.")

        else:
            conn.execute("""
                INSERT INTO marks
                (student_id, subject_id, marks_obtained)
                VALUES (?, ?, ?)
            """, (student_id, subject_id, marks_obtained))

            conn.commit()
            flash("Marks added successfully!")

    except ValueError:
        flash("Please enter valid marks.")

    except Exception:
        flash("Error: Marks may already be entered for this student and subject.")

    finally:
        if conn is not None:
            conn.close()

    return redirect(url_for("view_marks"))


# EDIT MARKS

@app.route("/edit_marks/<int:id>", methods=["GET", "POST"])
@login_required
def edit_marks(id):

    conn = get_connection()

    mark = conn.execute("""
        SELECT marks.id,
               marks.marks_obtained,
               subjects.max_marks,
               students.name AS student_name,
               subjects.subject_name
        FROM marks
        JOIN students ON marks.student_id = students.id
        JOIN subjects ON marks.subject_id = subjects.id
        WHERE marks.id = ?
    """, (id,)).fetchone()

    if mark is None:
        conn.close()
        flash("Marks record not found.")
        return redirect(url_for("view_marks"))

    if request.method == "POST":

        try:
            marks_obtained = float(request.form["marks_obtained"])

            if marks_obtained < 0 or marks_obtained > mark["max_marks"]:
                raise ValueError()

            conn.execute("""
                UPDATE marks
                SET marks_obtained = ?
                WHERE id = ?
            """, (marks_obtained, id))

            conn.commit()
            flash("Marks updated successfully!")

        except ValueError:
            flash("Enter valid marks within the maximum marks.")

        finally:
            conn.close()

        return redirect(url_for("view_marks"))

    conn.close()

    return render_template("edit_marks.html", mark=mark)


# DELETE MARKS

@app.route("/delete_marks/<int:id>")
@login_required
def delete_marks(id):

    conn = get_connection()

    conn.execute(
        "DELETE FROM marks WHERE id = ?", (id,)
    )

    conn.commit()
    conn.close()

    flash("Marks deleted successfully!")

    return redirect(url_for("view_marks"))


# RESULT MANAGEMENT
# FAILED STUDENTS

@app.route("/failed_students")
@login_required
def failed_students():

    conn = get_connection()

    students = conn.execute("""
        SELECT students.*
        FROM students
        JOIN marks ON students.id = marks.student_id
        JOIN subjects ON marks.subject_id = subjects.id
        GROUP BY students.id
        HAVING SUM(
            CASE
                WHEN CAST(marks.marks_obtained AS REAL)
                     < subjects.max_marks * 0.40
                THEN 1
                ELSE 0
            END
        ) > 0
        ORDER BY students.roll_no ASC
    """).fetchall()

    conn.close()

    return render_template(
        "failed_students.html",
        students=students
    )
# PASSED STUDENTS

@app.route("/passed_students")
@login_required
def passed_students():

    conn = get_connection()

    students = conn.execute("""
        SELECT students.*
        FROM students
        JOIN marks ON students.id = marks.student_id
        JOIN subjects ON marks.subject_id = subjects.id
        GROUP BY students.id
        HAVING
            SUM(
                CASE
                    WHEN CAST(marks.marks_obtained AS REAL)
                         < subjects.max_marks * 0.40
                    THEN 1
                    ELSE 0
                END
            ) = 0
            AND COUNT(marks.id) > 0
        ORDER BY students.roll_no ASC
    """).fetchall()

    conn.close()

    return render_template(
        "passed_students.html",
        students=students
    )
@app.route("/results")
@login_required
def view_results():

    conn = get_connection()

    students = conn.execute(
        "SELECT * FROM students ORDER BY roll_no"
    ).fetchall()

    conn.close()

    return render_template("results.html", students=students)


@app.route("/results/<int:student_id>")

def student_result(student_id):
    if "admin" not in session and session.get("student_id") != student_id:
    
        return redirect(url_for("student_login"))
    conn = get_connection()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (student_id,)
    ).fetchone()

    if student is None:
        conn.close()
        flash("Student not found.")
        return redirect(url_for("view_results"))

    marks = conn.execute("""
        SELECT
            subjects.subject_code,
            subjects.subject_name,
            subjects.max_marks,
            marks.marks_obtained
        FROM subjects
        LEFT JOIN marks
            ON subjects.id = marks.subject_id
            AND marks.student_id = ?
        ORDER BY subjects.subject_name
    """, (student_id,)).fetchall()

    conn.close()

    entered_marks = [
        mark for mark in marks
        if mark["marks_obtained"] is not None
    ]

    total = sum(
        float(mark["marks_obtained"])
        for mark in entered_marks
    )

    maximum = sum(
        float(mark["max_marks"])
        for mark in marks
    )

    percentage = round(
        (total / maximum) * 100, 2
    ) if maximum > 0 else 0

    if not marks:
        grade = "-"
        status = "Not Available"

    elif len(entered_marks) < len(marks):
        grade = "-"
        status = "Pending"

    else:
        passed = all(
            float(mark["marks_obtained"]) >=
            float(mark["max_marks"]) * 0.40
            for mark in marks
        )

        if not passed:
            grade = "F"
            status = "Fail"

        else:
            status = "Pass"

            if percentage >= 90:
                grade = "A+"
            elif percentage >= 80:
                grade = "A"
            elif percentage >= 70:
                grade = "B"
            elif percentage >= 60:
                grade = "C"
            elif percentage >= 50:
                grade = "D"
            else:
                grade = "E"
    if "admin" in session:
        back_url = request.referrer

        if not back_url or not back_url.startswith("/") or back_url.startswith("//"):
            back_url = url_for("dashboard")
    else:
        back_url = url_for("student_dashboard")
    return render_template(
        "result_detail.html",
        student=student,
        back_url=back_url,
        marks=marks,
        total=total,
        maximum=maximum,
        percentage=percentage,
        grade=grade,
        status=status,
    
    )


# DASHBOARD

@app.route("/dashboard")
@login_required
def dashboard():

    conn = get_connection()

    student_count = conn.execute(
        "SELECT COUNT(*) FROM students"
    ).fetchone()[0]

    subject_count = conn.execute(
        "SELECT COUNT(*) FROM subjects"
    ).fetchone()[0]

    marks_count = conn.execute(
        "SELECT COUNT(*) FROM marks"
    ).fetchone()[0]

    result_counts = conn.execute("""
        SELECT
            COALESCE(SUM(
                CASE WHEN failed_count = 0 THEN 1 ELSE 0 END
            ), 0) AS pass_count,

            COALESCE(SUM(
                CASE WHEN failed_count > 0 THEN 1 ELSE 0 END
            ), 0) AS fail_count

        FROM (
            SELECT students.id,
                SUM(
                    CASE
                        WHEN CAST(marks.marks_obtained AS REAL)
                             < subjects.max_marks * 0.40
                        THEN 1
                        ELSE 0
                    END
                ) AS failed_count

            FROM students
            JOIN marks ON students.id = marks.student_id
            JOIN subjects ON marks.subject_id = subjects.id

            GROUP BY students.id
        )
    """).fetchone()

    pass_count = result_counts["pass_count"]
    fail_count = result_counts["fail_count"]

    conn.close()

    return render_template(
        "dashboard.html",
        student_count=student_count,
        subject_count=subject_count,
        marks_count=marks_count,
        pass_count=pass_count,
        fail_count=fail_count
    )


# RUN APPLICATION

if __name__ == "__main__":
    app.run(debug=True)