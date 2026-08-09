from flask import Flask, render_template, request, redirect, session, url_for
from db import Base, engine, SessionLocal
import model
import PyPDF2
import docx
import ollama
import json


app = Flask(__name__)
app.secret_key = "supersecretkey"

# Create database tables
Base.metadata.create_all(bind=engine)


# =========================================================
# HOME
# =========================================================

@app.route("/")
def home():

    if "user" in session:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


# =========================================================
# SIGNUP
# =========================================================

@app.route("/signup", methods=["GET", "POST"])
def signup():

    db = SessionLocal()

    try:

        if request.method == "POST":

            email = request.form.get("email")
            password = request.form.get("password")

            if not email or not password:

                return render_template(
                    "signup.html",
                    error="Please fill all fields"
                )

            existing_user = db.query(model.User).filter_by(
                email=email
            ).first()

            if existing_user:

                return render_template(
                    "signup.html",
                    error="User already exists"
                )

            user = model.User(
                email=email,
                password=password
            )

            db.add(user)
            db.commit()

            return redirect(url_for("login"))

        return render_template("signup.html")

    finally:

        db.close()


# =========================================================
# LOGIN
# =========================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    db = SessionLocal()

    try:

        if request.method == "POST":

            email = request.form.get("email")
            password = request.form.get("password")

            user = db.query(model.User).filter_by(
                email=email,
                password=password
            ).first()

            print("USER FOUND:", user)

            if user:

                session["user"] = user.email

                print("LOGIN SUCCESSFUL")
                print("SESSION:", session)

                return redirect(url_for("dashboard"))

            else:

                return render_template(
                    "login.html",
                    error="Invalid email or password"
                )

        return render_template("login.html")

    finally:

        db.close()


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# =========================================================
# EXTRACT TEXT FROM PDF
# =========================================================

def extract_pdf_text(file):

    text = ""

    try:

        reader = PyPDF2.PdfReader(file)

        for page in reader.pages:

            page_text = page.extract_text()

            if page_text:
                text += page_text + "\n"

    except Exception as e:

        print("PDF ERROR:", e)

    return text


# =========================================================
# EXTRACT TEXT FROM DOCX
# =========================================================

def extract_docx_text(file):

    text = ""

    try:

        document = docx.Document(file)

        for paragraph in document.paragraphs:

            text += paragraph.text + "\n"

    except Exception as e:

        print("DOCX ERROR:", e)

    return text


# =========================================================
# REAL AI RESUME ANALYZER + RESUME SCORE
# =========================================================

def analyze_resume(resume, role):

    prompt = f"""
You are an expert AI Career Copilot and professional resume analyzer.

Analyze the candidate's resume specifically for the target career role.

TARGET ROLE:
{role}

RESUME:
{resume}

You MUST return ONLY valid JSON.

Use EXACTLY this structure:

{{
    "score": 0,
    "skills": [],
    "missing_skills": [],
    "roadmap": [],
    "interview_questions": []
}}

IMPORTANT RULES:

1. "score":
   - Must be an INTEGER between 0 and 100.
   - Score how well the resume matches the target role.
   - Consider skills, projects, education, experience and relevant technologies.

2. "skills":
   - List important skills that are actually present in the resume.
   - Do NOT invent skills that are not in the resume.

3. "missing_skills":
   - List important skills that are missing or insufficient for the target role.
   - Make them specific to the target role.

4. "roadmap":
   - Give 5 to 8 practical learning steps.
   - Prioritize the most important missing skills.

5. "interview_questions":
   - Give 5 to 8 interview questions.
   - Questions should match the candidate's resume and target role.

6. Make the analysis personalized.
7. Do not give the same generic result for every resume.
8. Do NOT use Markdown.
9. Do NOT add explanations outside the JSON.
"""


    try:

        print("\n==============================")
        print("Sending resume to Ollama...")
        print("Target Role:", role)
        print("==============================\n")

        response = ollama.chat(
            model="llama3.2:latest",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        ai_answer = response["message"]["content"].strip()

        print("\n========== RAW AI RESPONSE ==========")
        print(ai_answer)
        print("======================================\n")


        # -------------------------------------------------
        # Convert AI JSON text into Python dictionary
        # -------------------------------------------------

        try:

            result = json.loads(ai_answer)

        except json.JSONDecodeError:

            # Sometimes AI puts extra text around JSON.
            # Try to extract the JSON portion.

            start = ai_answer.find("{")
            end = ai_answer.rfind("}")

            if start != -1 and end != -1:

                json_text = ai_answer[start:end + 1]

                result = json.loads(json_text)

            else:

                raise ValueError(
                    "AI did not return valid JSON."
                )


        # -------------------------------------------------
        # Make sure score is a number
        # -------------------------------------------------

        try:

            result["score"] = int(result.get("score", 0))

        except (ValueError, TypeError):

            result["score"] = 0


        # Keep score between 0 and 100

        result["score"] = max(
            0,
            min(100, result["score"])
        )


        # -------------------------------------------------
        # Make sure all required fields exist
        # -------------------------------------------------

        result.setdefault("skills", [])
        result.setdefault("missing_skills", [])
        result.setdefault("roadmap", [])
        result.setdefault("interview_questions", [])


        print("\n========== FINAL RESULT ==========")
        print(result)
        print("==================================\n")


        return result


    except Exception as e:

        print("\n========== OLLAMA ERROR ==========")
        print(str(e))
        print("==================================\n")

        return {
            "score": 0,
            "skills": [],
            "missing_skills": [],
            "roadmap": [],
            "interview_questions": [],
            "ai_response": f"AI Error: {str(e)}",
            "error": True
        }


# =========================================================
# DASHBOARD
# =========================================================

@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():

    if "user" not in session:

        return redirect(url_for("login"))


    result = None


    if request.method == "POST":

        # -------------------------------------------------
        # Get target role
        # -------------------------------------------------

        role = request.form.get("role", "").strip()


        # -------------------------------------------------
        # Get pasted resume
        # -------------------------------------------------

        resume = request.form.get("resume", "").strip()


        # -------------------------------------------------
        # Get uploaded file
        # -------------------------------------------------

        uploaded_file = request.files.get("file")


        print("\n====================================")
        print("DASHBOARD REQUEST")
        print("ROLE:", role)
        print("====================================")


        # -------------------------------------------------
        # Process uploaded file
        # -------------------------------------------------

        if uploaded_file and uploaded_file.filename:

            filename = uploaded_file.filename.lower()

            print("UPLOADED FILE:", uploaded_file.filename)


            if filename.endswith(".pdf"):

                resume = extract_pdf_text(
                    uploaded_file
                )


            elif filename.endswith(".docx"):

                resume = extract_docx_text(
                    uploaded_file
                )


            elif filename.endswith(".txt"):

                resume = uploaded_file.read().decode(
                    "utf-8",
                    errors="ignore"
                )


            else:

                result = {
                    "score": 0,
                    "skills": [],
                    "missing_skills": [],
                    "roadmap": [],
                    "interview_questions": [],
                    "ai_response":
                        "Please upload a PDF, DOCX or TXT file.",
                    "error": True
                }

                return render_template(
                    "dashboard.html",
                    user=session["user"],
                    result=result
                )


        # -------------------------------------------------
        # Validate resume
        # -------------------------------------------------

        if not resume:

            result = {
                "score": 0,
                "skills": [],
                "missing_skills": [],
                "roadmap": [],
                "interview_questions": [],
                "ai_response":
                    "Please paste your resume or upload a resume file.",
                "error": True
            }


        # -------------------------------------------------
        # Validate role
        # -------------------------------------------------

        elif not role:

            result = {
                "score": 0,
                "skills": [],
                "missing_skills": [],
                "roadmap": [],
                "interview_questions": [],
                "ai_response":
                    "Please enter the career role you want to become.",
                "error": True
            }


        # -------------------------------------------------
        # Send resume to REAL AI
        # -------------------------------------------------

        else:

            result = analyze_resume(
                resume,
                role
            )


    return render_template(
        "dashboard.html",
        user=session["user"],
        result=result
    )


# =========================================================
# HISTORY
# =========================================================

@app.route("/history")
def history():

    if "user" not in session:

        return redirect(url_for("login"))


    return render_template(
        "history.html",
        history=session.get("history", [])
    )


# =========================================================
# FORGOT PASSWORD
# =========================================================

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        return render_template(
            "Forgot_password.html",
            message="Password reset feature coming soon"
        )


    return render_template(
        "Forgot_password.html"
    )

# =========================================================
# AI INTERVIEW PRACTICE
# =========================================================

@app.route("/interview", methods=["POST"])
def interview():

    if "user" not in session:
        return {"error": "Please login first."}, 401

    data = request.get_json()

    question = data.get("question", "")
    answer = data.get("answer", "")

    if not question or not answer:
        return {"error": "Question and answer are required."}, 400

    prompt = f"""
You are an AI Interview Coach.

Evaluate the candidate's answer.

INTERVIEW QUESTION:
{question}

CANDIDATE ANSWER:
{answer}

Give constructive feedback.

Use this format:

SCORE: X/10

WHAT YOU DID WELL:
- Point 1
- Point 2

WHAT TO IMPROVE:
- Point 1
- Point 2

BETTER ANSWER:
Give a short example of a stronger answer.

Be encouraging and professional.
"""

    try:

        response = ollama.chat(
            model="llama3.2:latest",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        feedback = response["message"]["content"]

        return {
            "feedback": feedback
        }

    except Exception as e:

        print("INTERVIEW AI ERROR:", e)

        return {
            "error": "AI could not process the answer. Make sure Ollama is running."
        }, 500


# =========================================================
# NEXT INTERVIEW QUESTION
# =========================================================

@app.route("/next-interview-question", methods=["POST"])
def next_interview_question():

    if "user" not in session:
        return {"error": "Please login first."}, 401

    data = request.get_json()

    previous_question = data.get(
        "previous_question",
        ""
    )

    prompt = f"""
You are an AI interviewer.

Generate ONE new interview question.

Previous question:
{previous_question}

Generate a different question.

The question should be useful for a candidate preparing for a technical job.

Return ONLY the interview question.
"""

    try:

        response = ollama.chat(
            model="llama3.2:latest",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        question = response["message"]["content"].strip()

        return {
            "question": question
        }

    except Exception as e:

        print("NEXT QUESTION ERROR:", e)

        return {
            "error": "Unable to generate the next question."
        }, 500

# =========================================================
# START AI INTERVIEW
# =========================================================

@app.route("/start-interview", methods=["POST"])
def start_interview():

    if "user" not in session:
        return {"error": "Please login first."}, 401

    prompt = """
You are an AI technical interviewer.

Start a professional job interview.

Generate ONE interview question for a candidate.

The question can be about:
- Python
- SQL
- Data Science
- Machine Learning
- Projects
- Databases
- Problem solving
- Technical concepts
- Behavioral questions

Make the question suitable for a fresher preparing for a technical job.

Do not provide the answer.

Return ONLY the interview question.
"""

    try:

        response = ollama.chat(
            model="llama3.2:latest",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        question = response["message"]["content"].strip()

        return {
            "question": question
        }

    except Exception as e:

        print("START INTERVIEW ERROR:", e)

        return {
            "error": "Could not generate interview question. Make sure Ollama is running."
        }, 500
# =========================================================
# RUN FLASK
# =========================================================

if __name__ == "__main__":

    app.run(debug=True)