"""Seed Hire Spark with 5 companies, 25 jobs and 6 accounts (plus 1 admin).

The companies are invented (no real brand names), so these are not real vacancies at real employers.
Every job accepts applications from 19 Nov 2026 to 1 Dec 2026 (IST); after that it shows as Expired.

    python -m app.seed            # idempotent
    python -m app.seed --reset    # drops ALL tables first
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import (
    Company, CompanyMember, EmploymentType, ExperienceLevel, Job, JobSkill, Post, Role, Skill,
    User, UserProfile, UserSkill, WorkMode,
)
from .security import hash_password

IST = timezone(timedelta(hours=5, minutes=30))
POSTED = datetime(2026, 11, 19, 9, 0, tzinfo=IST)
APPLY_START = datetime(2026, 11, 19, 0, 0, tzinfo=IST)
APPLY_DEADLINE = datetime(2026, 12, 1, 23, 59, 59, tzinfo=IST)

F, J, M, S = ExperienceLevel.fresher, ExperienceLevel.junior, ExperienceLevel.mid, ExperienceLevel.senior
ON, HY, RE = WorkMode.onsite, WorkMode.hybrid, WorkMode.remote
FT, INT = EmploymentType.full_time, EmploymentType.internship

# (name, industry, city, size, colour, about, culture, recruiter name, email, password)
COMPANIES = [
    ("Novacore Technologies", "SaaS", "Chennai, Tamil Nadu", "201-500", "#2563EB",
     "Novacore builds workflow automation software for logistics teams. Our platform handles millions of shipment events a day.",
     "Small squads, code review on every change, and a learning budget for every engineer.",
     "Meera Raghavan", "hr@novacore.dev", "Nova#Spark2026"),
    ("Brightpath Software", "IT Services", "Coimbatore, Tamil Nadu", "501-1000", "#059669",
     "Brightpath delivers custom web and enterprise applications for clients in banking, retail and manufacturing.",
     "Structured onboarding for freshers, mentor pairing and quarterly skill reviews.",
     "Arun Prakash", "hr@brightpath.dev", "Bright#Spark2026"),
    ("Cloudmint Systems", "Cloud Infrastructure", "Bengaluru, Karnataka", "51-200", "#7C3AED",
     "Cloudmint helps start-ups move to the cloud with managed Kubernetes, CI/CD pipelines and cost monitoring.",
     "Ownership-driven, remote-friendly and strong on documentation.",
     "Divya Menon", "hr@cloudmint.dev", "Cloud#Spark2026"),
    ("Datavista Analytics", "Data Analytics", "Hyderabad, Telangana", "51-200", "#D97706",
     "Datavista turns raw business data into dashboards and machine-learning models for retail and healthcare clients.",
     "Curious, data-first and generous with knowledge sharing.",
     "Karthik Subramanian", "hr@datavista.dev", "Data#Spark2026"),
    ("Pixelnest Digital", "Product Design & Engineering", "Pune, Maharashtra", "11-50", "#DB2777",
     "Pixelnest is a product studio designing and building web and mobile apps for consumer brands.",
     "Design and engineering sit together; we ship weekly and demo to clients every Friday.",
     "Sneha Kulkarni", "hr@pixelnest.dev", "Pixel#Spark2026"),
]
SEEKER = ("candidate@hirespark.dev", "Abi Candidate", "Spark#Seeker2026", "Aspiring Backend Developer")
ADMIN = ("admin@hirespark.dev", "Platform Admin", "Spark#Admin2026")

# (company index, title, role_track, skills, level, min_exp, (salary lo, hi), mode, city, vacancies, interview_mode, type, focus)
JOBS = [
    (0, "Python Backend Developer", "Python Developer", ["Python", "FastAPI", "PostgreSQL", "SQLAlchemy", "Docker"], F, 0, (400000, 700000), HY, "Chennai", 6, "both", FT, "REST APIs for our shipment-tracking platform"),
    (0, "Junior Backend Engineer", "Backend Developer", ["Python", "REST APIs", "SQL", "Redis", "Git"], J, 1, (600000, 1000000), ON, "Chennai", 3, "online", FT, "event-processing services and background workers"),
    (0, "Software Engineer", "Software Engineer", ["Data Structures", "Python", "Java", "SQL", "Git"], F, 0, (450000, 750000), ON, "Chennai", 10, "both", FT, "core platform features used by thousands of operators"),
    (0, "Frontend Developer (React)", "Full Stack Developer", ["JavaScript", "TypeScript", "React", "HTML", "CSS"], J, 1, (500000, 950000), HY, "Chennai", 2, "online", FT, "dashboards and real-time maps in the web app"),
    (0, "Python Developer Intern", "Python Developer", ["Python", "SQL", "Git"], F, 0, (180000, 240000), ON, "Chennai", 8, "onsite", INT, "internal tools and test automation (6-month internship)"),
    (1, "Java Developer", "Java Developer", ["Java", "Spring Boot", "SQL", "REST APIs", "Git"], J, 1, (400000, 900000), ON, "Coimbatore", 12, "both", FT, "banking and retail client applications"),
    (1, "Java Full Stack Developer", "Full Stack Developer", ["Java", "Spring Boot", "React", "SQL", "HTML", "CSS"], M, 3, (900000, 1600000), HY, "Coimbatore", 4, "both", FT, "end-to-end features from database to UI"),
    (1, "Associate Software Engineer (Fresher)", "Software Engineer", ["Data Structures", "Java", "Python", "SQL"], F, 0, (350000, 500000), ON, "Coimbatore", 25, "onsite", FT, "training, then a delivery team assignment"),
    (1, "QA Automation Engineer", "Software Engineer", ["Selenium", "Python", "SQL", "Git", "Test Automation"], J, 1, (400000, 800000), ON, "Coimbatore", 5, "online", FT, "automated regression suites for client releases"),
    (1, "Web Developer", "Full Stack Developer", ["HTML", "CSS", "JavaScript", "React", "Git"], F, 0, (300000, 550000), ON, "Coimbatore", 7, "both", FT, "responsive web apps for retail clients"),
    (2, "DevOps Engineer", "Software Engineer", ["Linux", "Docker", "Kubernetes", "AWS", "CI/CD", "Git"], M, 3, (1200000, 2200000), RE, "Remote (India)", 3, "online", FT, "managed Kubernetes clusters and deployment pipelines"),
    (2, "Cloud Support Engineer", "Software Engineer", ["Linux", "AWS", "Python", "Networking", "Git"], F, 0, (400000, 650000), HY, "Bengaluru", 6, "both", FT, "customer cloud incidents and automation scripts"),
    (2, "Senior Backend Engineer", "Backend Developer", ["Python", "PostgreSQL", "Redis", "Docker", "Microservices", "Kubernetes"], S, 5, (2000000, 3200000), HY, "Bengaluru", 2, "both", FT, "the control plane behind our cost-monitoring product"),
    (2, "Site Reliability Engineer", "Software Engineer", ["Linux", "Python", "Kubernetes", "Monitoring", "CI/CD"], M, 2, (1000000, 1800000), RE, "Remote (India)", 2, "online", FT, "reliability, alerting and incident response"),
    (2, "Backend Developer Intern", "Backend Developer", ["Python", "REST APIs", "SQL", "Git"], F, 0, (150000, 240000), HY, "Bengaluru", 5, "online", INT, "internal APIs and developer tooling (6-month internship)"),
    (3, "Data Analyst", "Data Analyst", ["SQL", "Excel", "Python", "Pandas", "Power BI"], F, 0, (350000, 650000), ON, "Hyderabad", 8, "both", FT, "KPI dashboards for retail clients"),
    (3, "Senior Data Analyst", "Data Analyst", ["SQL", "Python", "Pandas", "Tableau", "Power BI"], S, 5, (1400000, 2200000), HY, "Hyderabad", 2, "online", FT, "analytics strategy and stakeholder reporting"),
    (3, "Machine Learning Engineer", "AI/ML Engineer", ["Python", "Machine Learning", "TensorFlow", "PyTorch", "Pandas", "NumPy"], M, 2, (1000000, 2000000), HY, "Hyderabad", 3, "both", FT, "forecasting and classification models in production"),
    (3, "Machine Learning Intern", "AI/ML Engineer", ["Python", "Machine Learning", "NumPy", "Pandas"], F, 0, (180000, 300000), ON, "Hyderabad", 6, "onsite", INT, "model experiments and data cleaning (6-month internship)"),
    (3, "Data Engineer", "Backend Developer", ["Python", "SQL", "Airflow", "PostgreSQL", "Docker"], J, 1, (700000, 1300000), HY, "Hyderabad", 4, "online", FT, "data pipelines feeding our analytics platform"),
    (4, "Full Stack Developer", "Full Stack Developer", ["JavaScript", "TypeScript", "React", "Node.js", "MongoDB", "Git"], M, 2, (800000, 1500000), HY, "Pune", 3, "both", FT, "client web apps from design handoff to launch"),
    (4, "Frontend Developer", "Full Stack Developer", ["JavaScript", "React", "HTML", "CSS", "Tailwind CSS"], J, 1, (450000, 900000), HY, "Pune", 4, "online", FT, "pixel-accurate, accessible interfaces"),
    (4, "UI Developer (Fresher)", "Full Stack Developer", ["HTML", "CSS", "JavaScript", "Git"], F, 0, (300000, 480000), ON, "Pune", 6, "onsite", FT, "turning Figma designs into responsive pages"),
    (4, "Node.js Backend Developer", "Backend Developer", ["Node.js", "JavaScript", "MongoDB", "REST APIs", "Git"], J, 1, (500000, 1000000), RE, "Remote (India)", 2, "online", FT, "APIs and integrations for mobile apps"),
    (4, "Software Engineer Intern", "Software Engineer", ["JavaScript", "Python", "Git", "Data Structures"], F, 0, (120000, 220000), ON, "Pune", 5, "both", INT, "feature work alongside senior engineers (6-month internship)"),
]

DESC = (
    "{company} is hiring a {title} for its {city} team. {about}\n\n"
    "What you'll do\n"
    "- Work on {focus}.\n"
    "- Design, build, test and ship features with a small team; take part in code reviews.\n"
    "- Write clean, tested code and document what you build.\n\n"
    "What we're looking for\n"
    "- {exp}\n"
    "- Hands-on skills in: {skills}.\n"
    "- Clear communication and a habit of learning.\n\n"
    "Hiring process: resume screening, aptitude test, technical test, AI interview, then a {interview} final round.\n"
    "Vacancies: {vac}. Apply between 19 Nov 2026 and 1 Dec 2026."
)


from .models import Course  # noqa: E402


def _course(title, cat, level, hours, price, summary, accent, modules):
    return Course(title=title, summary=summary, description=summary + " Short lessons, real examples, a checklist after every module.", category=cat, level=level,
                  instructor="Hire Spark Academy", duration_hours=hours, price_paise=price, accent=accent,
                  modules=[{"title": m, "video_url": None,
                    "exercise": {"title": f"{m}: practice task", "instructions": f"Apply what you learned in '{m}'. Write a short solution or explanation (and a link to your code if you have one). The admin will review it and send feedback."},
                    "lessons": [{"title": l, "minutes": 6, "video_url": None, "content": f"{l}\n\nKey ideas, a worked example and a short exercise for this lesson."} for l in ls]} for m, ls in modules])


def _seed_platform(db, admin, companies, seeker) -> None:
    from .models import Ad, CareerGuide, Company, CompanyMember, Course, Entitlement
    from .routers.payments import ensure_catalog
    from .services.billing import grant

    ensure_catalog(db)
    hs = Company(name="Hire Spark", industry="Recruitment technology", location="India", employee_count="11-50", logo_color="#4F46E5", is_verified=True, is_platform=True,
                 description="Hire Spark connects job seekers and employers with fair, proctored assessments, AI interviews and a professional network.",
                 culture="Transparent hiring, respect for candidates' time, and honest feedback.")
    db.add(hs)
    db.flush()
    db.add(CompanyMember(company_id=hs.id, user_id=admin.id, title="Platform administrator"))
    for c in companies:  # seeded employers get a yearly plan so the demo is not blocked by the free limit
        grant(db, "hiring_yearly", days=365, company_id=c.id)
    db.add_all([
        _course("Python for Backend Beginners", "Engineering", "beginner", 6, 0, "Variables to APIs: the Python you need for your first backend role.", "#2563EB",
                [("Basics", ["Types and control flow", "Functions", "Files and errors"]), ("Web APIs", ["HTTP in 10 minutes", "Your first FastAPI route", "Talking to a database"])]),
        _course("SQL Interview Mastery", "Data", "intermediate", 5, 29900, "Joins, window functions and the query patterns interviewers love.", "#059669",
                [("Core SQL", ["SELECT and filtering", "Joins explained", "Aggregation"]), ("Advanced", ["Window functions", "CTEs", "Query plans"])]),
        _course("Crack the Aptitude Round", "Career", "beginner", 4, 14900, "Quantitative, logical and verbal practice with timing strategy.", "#D97706",
                [("Quant", ["Percentages and ratios", "Time and work"]), ("Logic", ["Series and puzzles", "Data interpretation"])]),
        _course("Resume and LinkedIn Makeover", "Career", "beginner", 2, 0, "Turn your experience into bullets that recruiters actually read.", "#DB2777",
                [("Resume", ["Structure that passes ATS", "Writing impact bullets"]), ("Profile", ["Headline and About", "Getting noticed"])]),
        _course("System Design Essentials", "Engineering", "advanced", 8, 49900, "Scalability, caching, queues and how to talk through a design.", "#7C3AED",
                [("Foundations", ["Requirements and estimation", "Load balancing", "Caching"]), ("Patterns", ["Queues", "Sharding", "Case study: URL shortener"])]),
    ])
    db.add(CareerGuide(title="How to prepare for your first tech interview", category="Interviews", summary="A 4-week plan for freshers.",
                       body="Week 1: revise one language and core data structures.\nWeek 2: build and explain two projects.\nWeek 3: practise aptitude and SQL.\nWeek 4: mock interviews and polish your resume.\n\nThe admin can add a guidance video to this guide from Admin > Career guides."))
    db.add(Ad(title="Get hired faster with a Boosted profile", body="Show up first in recruiter searches for 30 days.", cta="See plans", link_url="/billing", audience="job_seeker", accent="#4F46E5", created_by=admin.id))
    db.add(Ad(title="Hire with confidence", body="Unlimited jobs, proctored tests and ranked reports with a Hiring plan.", cta="View plans", link_url="/billing", audience="recruiter", accent="#0F766E", created_by=admin.id))


def run(reset: bool = False) -> None:
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == ADMIN[0])):
            print("Data already present; skipping. Use --reset to start over.")
            return
        cache: dict[str, Skill] = {s.name: s for s in db.scalars(select(Skill))}

        def skill(name: str) -> Skill:
            if name not in cache:
                cache[name] = Skill(name=name)
                db.add(cache[name])
                db.flush()
            return cache[name]

        companies, recruiters = [], []
        for name, industry, loc, size, color, about, culture, rname, email, pw in COMPANIES:
            c = Company(name=name, industry=industry, location=loc, employee_count=size, logo_color=color,
                        description=about, culture=culture, is_verified=True, is_sample=False)
            db.add(c)
            u = User(email=email, full_name=rname, role=Role.recruiter, password_hash=hash_password(pw))
            u.profile = UserProfile(headline=f"Talent Acquisition at {name}", location=loc, about=f"Recruiting for {name}.")
            db.add(u)
            db.flush()
            db.add(CompanyMember(company_id=c.id, user_id=u.id, title="Talent Acquisition"))
            companies.append(c)
            recruiters.append(u)

        for ci, title, track, skills, lvl, exp, (lo, hi), mode, city, vac, imode, etype, focus in JOBS:
            c, rec = companies[ci], recruiters[ci]
            expl = "Freshers (0 years) are welcome." if exp == 0 else f"At least {exp:g} year(s) of relevant experience."
            j = Job(
                company_id=c.id, posted_by=rec.id, title=title, location=city,
                description=DESC.format(company=c.name, title=title, city=city, about=c.description, focus=focus, exp=expl,
                                        skills=", ".join(skills), interview={"online": "video", "onsite": "onsite", "both": "video or onsite"}[imode], vac=vac),
                work_mode=mode, employment_type=etype, experience_level=lvl, min_experience_years=exp,
                salary_min=lo, salary_max=hi, role_track=track, is_sample=False,
                vacancies=vac, apply_start=APPLY_START, apply_deadline=APPLY_DEADLINE, interview_mode=imode,
                created_at=POSTED,
            )
            db.add(j)
            db.flush()
            for s in skills:
                db.add(JobSkill(job_id=j.id, skill_id=skill(s).id))

        email, name, pw, headline = SEEKER
        seeker = User(email=email, full_name=name, role=Role.job_seeker, password_hash=hash_password(pw))
        seeker.profile = UserProfile(headline=headline, location="Tamil Nadu, India", about="Fresher looking for a backend developer role.")
        admin = User(email=ADMIN[0], full_name=ADMIN[1], role=Role.admin, password_hash=hash_password(ADMIN[2]))
        admin.profile = UserProfile(headline="Administrator")
        db.add_all([seeker, admin])
        db.flush()
        for s in ("Python", "FastAPI", "SQL", "PostgreSQL"):
            db.add(UserSkill(user_id=seeker.id, skill_id=skill(s).id))
        for rec, c in zip(recruiters, companies):
            db.add(Post(author_id=rec.id, content=f"{c.name} is hiring! Applications are open until 1 Dec 2026. #hiring #careers"))
        db.flush()
        _seed_platform(db, admin, companies, seeker)
        db.commit()
        print(f"Seeded {len(COMPANIES)} companies, {len(JOBS)} jobs, {len(COMPANIES)} recruiters, 1 job seeker and 1 admin.")


if __name__ == "__main__":
    import sys

    run(reset="--reset" in sys.argv)
