import json

def analyze_resume(resume, role):
    try:
        # Simple logic (you can upgrade later to real AI)

        resume_lower = resume.lower()
        role_lower = role.lower()

        # Basic skill detection
        skills = []

        if "python" in resume_lower:
            skills.append("Python")
        if "flask" in resume_lower:
            skills.append("Flask")
        if "html" in resume_lower:
            skills.append("HTML")
        if "css" in resume_lower:
            skills.append("CSS")
        if "javascript" in resume_lower:
            skills.append("JavaScript")

        # Expected skills for role
        expected_skills = ["Python", "Flask", "SQL", "Git", "Docker"]

        missing_skills = [s for s in expected_skills if s not in skills]

        # Roadmap
        roadmap = []
        for skill in missing_skills:
            roadmap.append(f"Learn {skill}")

        if not roadmap:
            roadmap.append("Build advanced real-world projects")

        # Interview Questions
        interview_questions = [
            "Explain your recent project",
            "What is REST API?",
            "What is Flask?",
            "How does Git work?",
            "What is Docker?"
        ]

        return {
            "skills": skills,
            "missing_skills": missing_skills,
            "roadmap": roadmap,
            "interview_questions": interview_questions
        }

    except Exception as e:
        return {
            "error": str(e),
            "skills": [],
            "missing_skills": [],
            "roadmap": [],
            "interview_questions": []
        }