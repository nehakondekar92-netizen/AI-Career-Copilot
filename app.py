from flask import Flask, render_template, request, redirect, session, url_for
from db import Base, engine, SessionLocal
import model
import PyPDF2
import docx
import json
import os

from dotenv import load_dotenv
from groq import Groq


# =========================================================
# LOAD ENVIRONMENT VARIABLES
# =========================================================

load_dotenv()


# =========================================================
# FLASK APP
# =========================================================

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "supersecretkey"
)


# =========================================================
# CREATE DATABASE TABLES
# =========================================================

Base.metadata.create_all(bind=engine)


# =========================================================
# GROQ CLIENT
# =========================================================

groq_api_key = os.environ.get("GROQ_API_KEY")

if not groq_api_key:
    print("WARNING: GROQ_API_KEY is not set in .env")

client = Groq(api_key=groq_api_key) if groq_api_key else None

# Current Groq production model
GROQ_MODEL = "openai/gpt-oss-20b"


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

            email = request.form.get("email", "").strip()
            password = request.form.get("password", "")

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

            email = request.form.get("email", "").strip()
            password = request.form.get("password", "")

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
# GROQ HELPER
# =========================================================

def ask_groq(prompt, system_message=None, json_mode=False):

    if client is None:

        raise RuntimeError(
            "GROQ_API_KEY is missing. Add it to your .env file."
        )

    messages = []

    if system_message:

        messages.append({
            "role": "system",
            "content": system_message
        })

    messages.append({
        "role": "user",
        "content": prompt
    })

    request_data = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": 0.2,
        "max_completion_tokens": 4000
    }

    # JSON mode is used ONLY for resume analysis
    if json_mode:

        request_data["response_format"] = {
            "type": "json_object"
        }

    response = client.chat.completions.create(
        **request_data
    )

    return response.choices[0].message.content.strip()


# =========================================================
# RESUME ANALYZER
# =========================================================

def analyze_resume(resume, role):

    prompt = f"""
You are an expert AI Career Copilot and professional resume analyzer.

Analyze the candidate's resume specifically for the target career role.

TARGET ROLE:
{role}

RESUME:
{resume}

Return ONLY valid JSON.

Use EXACTLY this structure:

{{
    "score": 0,
    "skills": [],
    "missing_skills": [],
    "roadmap": [],
    "interview_questions": []
}}

IMPORTANT RULES:

1. score:
   - Must be an INTEGER between 0 and 100.
   - Score how well the resume matches the target role.
   - Consider skills, projects, education, experience and technologies.

2. skills:
   - List important skills actually present in the resume.
   - Do NOT invent skills.

3. missing_skills:
   - List important skills missing or insufficient for the target role.
   - Make them specific to the target role.

4. roadmap:
   - Give exactly 6 practical learning steps.
   - Prioritize the most important missing skills.

5. interview_questions:
   - Give exactly 15 interview questions.
   - Mix technical, project and behavioral questions.
   - Make them relevant to the resume and target role.

6. Make the analysis personalized.

7. Do NOT give the same generic result for every resume.

8. Do NOT use Markdown.

9. Do NOT add explanations outside the JSON.

Return JSON only.
"""

    try:

        print("\n==============================")
        print("Sending resume to Groq...")
        print("Model:", GROQ_MODEL)
        print("Target Role:", role)
        print("==============================\n")

        ai_answer = ask_groq(
            prompt,
            system_message=(
                "You are an expert career assistant. "
                "Return only valid JSON."
            ),
            json_mode=True
        )

        print("\n========== RAW AI RESPONSE ==========")
        print(ai_answer)
        print("======================================\n")

        # -------------------------------------------------
        # PARSE JSON
        # -------------------------------------------------

        try:

            result = json.loads(ai_answer)

        except json.JSONDecodeError:

            start = ai_answer.find("{")
            end = ai_answer.rfind("}")

            if start != -1 and end != -1:

                json_text = ai_answer[
                    start:end + 1
                ]

                result = json.loads(json_text)

            else:

                raise ValueError(
                    "AI did not return valid JSON."
                )

        # -------------------------------------------------
        # SCORE
        # -------------------------------------------------

        try:

            result["score"] = int(
                result.get("score", 0)
            )

        except (ValueError, TypeError):

            result["score"] = 0

        result["score"] = max(
            0,
            min(100, result["score"])
        )

        # -------------------------------------------------
        # REQUIRED FIELDS
        # -------------------------------------------------

        if not isinstance(
            result.get("skills"),
            list
        ):
            result["skills"] = []

        if not isinstance(
            result.get("missing_skills"),
            list
        ):
            result["missing_skills"] = []

        if not isinstance(
            result.get("roadmap"),
            list
        ):
            result["roadmap"] = []

        if not isinstance(
            result.get("interview_questions"),
            list
        ):
            result["interview_questions"] = []

        print("\n========== FINAL RESULT ==========")
        print(result)
        print("==================================\n")

        return result

    except Exception as e:

        print("\n========== GROQ ERROR ==========")
        print(str(e))
        print("================================\n")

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

        role = request.form.get(
            "role",
            ""
        ).strip()

        resume = request.form.get(
            "resume",
            ""
        ).strip()

        uploaded_file = request.files.get("file")

        print("\n====================================")
        print("DASHBOARD REQUEST")
        print("ROLE:", role)
        print("====================================")

        # -------------------------------------------------
        # PROCESS UPLOADED FILE
        # -------------------------------------------------

        if uploaded_file and uploaded_file.filename:

            filename = uploaded_file.filename.lower()

            print(
                "UPLOADED FILE:",
                uploaded_file.filename
            )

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
        # VALIDATE RESUME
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
        # VALIDATE ROLE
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
        # ANALYZE RESUME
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
# AI INTERVIEW FEEDBACK
# =========================================================

@app.route("/interview", methods=["POST"])
def interview():

    if "user" not in session:

        return {
            "error": "Please login first."
        }, 401

    data = request.get_json() or {}

    question = data.get(
        "question",
        ""
    ).strip()

    answer = data.get(
        "answer",
        ""
    ).strip()

    if not question or not answer:

        return {
            "error":
                "Question and answer are required."
        }, 400

    prompt = f"""
You are an AI Interview Coach.

Evaluate the candidate's answer.

INTERVIEW QUESTION:
{question}

CANDIDATE ANSWER:
{answer}

Give constructive and encouraging feedback.

Use exactly this format:

SCORE: X/10

WHAT YOU DID WELL:
- Point 1
- Point 2

WHAT TO IMPROVE:
- Point 1
- Point 2

BETTER ANSWER:
Give a short example of a stronger answer.

Be professional and helpful.
"""

    try:

        feedback = ask_groq(
            prompt,
            system_message=(
                "You are a professional technical "
                "interview coach."
            )
        )

        return {
            "feedback": feedback
        }

    except Exception as e:

        print(
            "INTERVIEW AI ERROR:",
            e
        )

        return {
            "error":
                "AI could not process the answer."
        }, 500


# =========================================================
# NEXT INTERVIEW QUESTION
# =========================================================

@app.route(
    "/next-interview-question",
    methods=["POST"]
)
def next_interview_question():

    if "user" not in session:

        return {
            "error":
                "Please login first."
        }, 401

    data = request.get_json() or {}

    previous_question = data.get(
        "previous_question",
        ""
    ).strip()

    prompt = f"""
You are an AI technical interviewer.

Generate ONE new interview question.

Previous question:
{previous_question}

Generate a DIFFERENT question.

The question should be useful for a fresher
preparing for a technical job.

It can cover:

- Python
- SQL
- Data Science
- Machine Learning
- Projects
- Databases
- Problem solving
- Technical concepts
- Behavioral questions

Return ONLY the question.
"""

    try:

        question = ask_groq(
            prompt,
            system_message=(
                "You are an experienced technical interviewer."
            )
        )

        return {
            "question": question
        }

    except Exception as e:

        print(
            "NEXT QUESTION ERROR:",
            e
        )

        return {
            "error":
                "Unable to generate the next question."
        }, 500


# =========================================================
# START AI INTERVIEW
# =========================================================

@app.route(
    "/start-interview",
    methods=["POST"]
)
def start_interview():

    if "user" not in session:

        return {
            "error":
                "Please login first."
        }, 401

    prompt = """
You are an AI technical interviewer.

Start a professional job interview.

Generate ONE interview question for a fresher.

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

Make the question suitable for a fresher
preparing for a technical job.

Do not provide the answer.

Return ONLY the interview question.
"""

    try:

        question = ask_groq(
            prompt,
            system_message=(
                "You are a professional technical interviewer."
            )
        )

        return {
            "question": question
        }

    except Exception as e:

        print(
            "START INTERVIEW ERROR:",
            e
        )

        return {
            "error":
                "Could not generate interview question."
        }, 500


# =========================================================
# RUN FLASK
# =========================================================

if __name__ == "__main__":

    app.run(
        debug=True
    )