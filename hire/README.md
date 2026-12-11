# Hire Spark

AI-powered recruitment and networking platform: Indeed-style job discovery with application windows and vacancies,
transparent ATS scoring, proctored assessments (aptitude, technical with a multi-language compiler, AI interview),
recruiter dashboards, same-time scheduling for everyone, and a final onsite / video-call message.

Stack: React + TypeScript + Tailwind + TanStack Query · FastAPI + SQLAlchemy + Alembic · SQLite (default) or PostgreSQL · JWT · WebSockets.

## Quick start

**Docker (PostgreSQL, API with compilers, web):**
```bash
docker compose up --build        # web: http://localhost:5173  ·  API docs: http://localhost:8000/docs
```

**Local development:**
```bash
cd backend
python -m venv .venv && . .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m alembic upgrade head && python -m app.seed   # creates the tables + sample data
uvicorn app.main:app --reload

cd frontend && npm install && npm run dev              # http://localhost:5173 (proxies /api -> :8000)
```
`npm install` also copies the MediaPipe eye-tracking files into `frontend/public/mediapipe` (no CDN needed at run time).

> **Upgrading from an older build?** The data changed (5 companies / 25 jobs / new accounts). Delete the old database
> (`backend/hirespark.db`, or drop/recreate your PostgreSQL database) and run the two commands above again,
> or run `python -m app.seed --reset`.

## What is new in this release (network, profile, payments, learning)

| Area | What you get |
|---|---|
| Network | Search people and companies, followers and following lists (visible to others unless hidden), connections, company follow, private messages and group chats, a videos tab, saved posts, share to connections or groups |
| Profile | LinkedIn-style page with accent colours, cover and photo, edit or delete every section, education percentage or CGPA, profile strength meter, open-to-work, "who viewed your profile", full public view with Connect, Follow and Message |
| Settings and notifications | Notification and privacy preferences, password change, deactivate account; notification centre where clicking an item opens the right place (a message opens that chat) |
| Recruiter | Overall and per-test (aptitude, technical, AI interview) top-scorer boards, candidate filters, PDF and Excel reports, top performers across jobs, talent search |
| Company page | Company information only, with badges (Verified, Actively hiring, Pro employer, plus admin-awarded Top employer, Fast responder, Great culture, Official) |
| Admin | Ads shown to every user (audience, placement, impressions and clicks), company badges, product pricing, course pricing, orders and revenue |
| Money | Companies pay monthly or yearly to hire (free companies: 3 active jobs and 5 talent results), users pay for profile boost, profile insights (named viewers), Resume Maker Pro, Career Pro and individual courses. Prices are set by the admin. Receipts are PDFs. |
| Learning | Courses (free or paid) with lessons and progress, career guidance (skill gap, 90-day plan, matching jobs and courses), resume maker with four templates and PDF export |

### Payments
Without Razorpay keys the app uses a **TEST gateway**: the checkout window is simulated and no money moves (a banner says so). To take real payments set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` in `backend/.env`; the app then creates Razorpay orders, verifies the payment signature on the server and also accepts the webhook. The Razorpay path follows their documented API but was **not** exercised against their servers in development. Use Razorpay test keys first.

### Upgrading an existing database
```
cd backend
alembic upgrade head            # migration 0005 adds the new tables and columns
python -m app.seed --reset      # only if you want fresh demo data (this wipes the database)
```
The price list (products) is created automatically on startup; the admin can then change prices in Admin > Pricing.

## What changed in this release (v4)

1. **Round board (Recruiter → job → "Round board")** - for Resume, Aptitude, Technical and AI interview, filter the list, tick the worthy candidates and press *Move ticked to <next round>* (optionally with a deadline). Visible candidates you leave unticked get a polite decline (email + notification). A test score never moves anyone on by itself any more.
2. **Only your questions.** Nothing is random or generated. Aptitude, technical and AI-interview papers are exactly what the recruiter wrote (Recruiter → job → Questions). A round cannot be opened until it has questions. Technical has **no multiple-choice or fill-in-the-blank**. AI-interview questions are written per job and each has a strict **2-minute** limit (server clock + on-screen countdown, auto-submit at 0:00). Pass mark = 50% of your paper.
3. **Selection** - when a candidate is selected (board or status change) the company sends a congratulation chat message plus notification and email.
4. **Courses** - the admin edits every module: module video, lesson videos, notes and an exercise. Students submit their work; it lands in Admin → *Exercise reviews* where the admin scores it and sends feedback.
5. **Career guidance** - Admin → *Career guides*: text + video + thumbnail, optionally premium (needs Career Pro). A congratulation pop-up and notification follow every purchase. Ads can carry a **video**, and the feed shows several ads (every third post).
6. **Resume maker** - 8 free templates (classic, modern, compact, executive, elegant, creative, minimal, tech). Pay once to remove the watermark.
7. **Profile** - Featured (text + photo + video + link), Services and Activity (posts / comments / likes).

Upgrading an existing database: `cd backend && alembic upgrade head` (migration 0006). Fresh demo data: `python -m app.seed --reset`.
Admin uploads accept MP4/WebM up to 150 MB (user videos 40 MB).

## Accounts (generated by the seed)

| Role | Email | Password |
|---|---|---|
| Recruiter, Novacore Technologies (Chennai) | `hr@novacore.dev` | `Nova#Spark2026` |
| Recruiter, Brightpath Software (Coimbatore) | `hr@brightpath.dev` | `Bright#Spark2026` |
| Recruiter, Cloudmint Systems (Bengaluru) | `hr@cloudmint.dev` | `Cloud#Spark2026` |
| Recruiter, Datavista Analytics (Hyderabad) | `hr@datavista.dev` | `Data#Spark2026` |
| Recruiter, Pixelnest Digital (Pune) | `hr@pixelnest.dev` | `Pixel#Spark2026` |
| Job seeker | `candidate@hirespark.dev` | `Spark#Seeker2026` |
| Admin (extra) | `admin@hirespark.dev` | `Spark#Admin2026` |

Each company has 5 jobs (25 in total). **Every job accepts applications from 19 Nov 2026 to 1 Dec 2026; after that it shows
"Applications closed" and applying is refused by the server.** Cards show vacancies and the interview option (online / onsite / both).
The companies are invented: no real brand names are used for fake vacancies.

## Google login
Set `GOOGLE_CLIENT_ID` in `backend/.env` (Google Cloud Console → Credentials → OAuth client ID → *Web application*,
add `http://localhost:5173` to *Authorized JavaScript origins*). The login page then shows **Continue with Google**;
the server verifies the ID token, creates a job-seeker account on first use, and links by verified email afterwards.
Without a client ID the button explains how to enable it and email login still works.

## What each requirement does

| Area | Behaviour |
|---|---|
| Login / refresh | No demo-account panel; redesigned page with the Hire Spark logo. Login, Google sign-in and logout clear the query cache and hard-redirect, so no manual refresh is needed and nothing from the previous user is shown. |
| Aptitude | 30 questions: multiple choice **and fill-in-the-blank** (case/punctuation-insensitive, numeric tolerance). Never repeats for a candidate; fresh ones are generated when the bank runs out. |
| Technical | 6 questions / 60 marks. Types: MCQ, **programs in Python, Java, JavaScript, C and C++** (stdin/stdout, hidden tests, *Run sample tests* button), **HTML/CSS** (parsed and checked, live preview), SQL, debugging. Compiler availability is detected; the language list greys out missing ones. |
| Question generation | Parameterised generators create new programming problems every time (expected output comes from a reference solution). With `ANTHROPIC_API_KEY`, Claude can also write new problems; they are only used after their reference solution runs correctly. Recruiters can add their own blank / program / MCQ / coding / SQL questions per job. |
| AI interview | Exactly **10 questions**, never repeating (also not across the same candidate's other interviews). Claude generates them when a key is set, otherwise a large built-in bank is used. |
| Proctoring | Camera + **microphone must stay on**; **eye tracking** (MediaPipe iris landmarks) and head-pose; **2+ faces** flagged; phone/book detection (COCO-SSD); voice and background-sound detection with a beep; tab switch, copy/paste, full-screen exit. Gaze/voice/noise are *soft* warnings (every 3rd counts as one violation); other events count at once; 3 violations end the test. |
| Recordings | The webcam + mic recording is uploaded in 10-second chunks during the test and interview. Recruiters watch or download it from **Review** and **Reports → Proctoring**. Only the owning company's recruiters (and admins) can access it. |
| Feed videos | Posts accept MP4/WebM (40 MB max, magic-number checked) in addition to photos. |
| Recruiter dashboards | Per job: **Reports** with funnel, **top ranking by marks**, **completed all rounds**, **interview attendees**, **proctoring report with videos**, CSV export (leaderboard / completed / proctoring / full). A company overview endpoint is at `GET /recruiter/overview`. |
| Same time for everyone | **Reports → Schedule everyone**: set one window per round (aptitude, technical, AI interview). Every candidate is notified by email + in-app; the server refuses starts before it opens or after it closes. You can also add one interview date (AI, video with link, or onsite) for every applicant at once. |
| Final step | **Reports → Final step message**: after a candidate finishes all rounds and you have submitted your interview review, send them a chat message + notification + email: **onsite** (address) or **video call** (Zoom / Meet / Teams, date, time, meeting link). Also creates the interview slot in their schedule. |

## Folder structure
```
backend/app/
  main.py config.py models.py schemas.py security.py deps.py seed.py
  routers/   auth(+Google) users jobs applications assessments interviews questions social messaging admin public
             media (recordings + feed video)  recruiter (reports, windows, bulk schedule, next-step)
  services/  code_runner (5 languages) web_grader question_bank(+_programs,_extra) ai ats resume_parser windows
             notifier emailer scheduler storage embeddings
backend/alembic/versions/  0001 ... 0004_hire_spark_features
backend/tests/             55 tests (pytest)
frontend/src/  pages/ components/ (Proctor, JobReports, QuestionManager, ...) lib/ (api, auth, gaze)
```

## Compilers needed on the machine that runs the API
`python` (always), `node` (JavaScript), `gcc` (C), `g++` (C++), `javac` + `java` (Java). The Docker image installs all of them.
On Windows install Node, a JDK and MinGW-w64/MSYS2 and put them on `PATH`; anything missing is shown as
"not installed on server" in the language picker, and the rest keeps working.

## Tests
```bash
cd backend && python -m pytest -q          # 55 tests, SQLite
TEST_DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/hirespark_test python -m pytest -q   # same suite on PostgreSQL
cd frontend && npx tsc --noEmit && npm run build
```
Includes an OpenAPI walk (every protected endpoint rejects anonymous calls), a coverage test that fails if any endpoint is never
called successfully, and a migration-vs-models drift check.

## Security
bcrypt · JWT access + refresh with token types enforced · role-based permissions · other companies' data returns 404 ·
upload validation (magic numbers, size caps, random names) · parameterised SQL · rate limits on auth and code runs ·
server-enforced timers and windows · CSV export neutralises spreadsheet-formula injection · feed video and meeting links are validated.
Keep `backend/.env` out of version control and use a long random `SECRET_KEY`.

## Limits worth knowing
- Browser proctoring is a deterrent and audit trail, not tamper-proof: treat flags as signals for human review.
  Eye tracking is a heuristic (iris position + head pose); glasses, lighting and camera angle affect it.
  Phone/book detection downloads the COCO-SSD model on first use; if that is blocked the face, gaze, audio and tab rules still work.
- Voice detection cannot tell *who* is speaking. During the AI interview, sound is allowed while the candidate dictates an answer or the question is read aloud.
- Recordings need a browser with `MediaRecorder` (Chrome, Edge, Firefox). Safari may not record WebM.
- The code runner isolates with a subprocess, resource limits (POSIX), timeouts and an output cap. For production, run it in a
  container/gVisor worker with no network.
- Sample times are shown in IST in messages; browsers send local time for scheduling.
- Verified: backend tests on SQLite and PostgreSQL 16, TypeScript build, and a headless-Chrome pass over the login, job list,
  assessment with fake camera (eye tracking + recording upload) and recruiter reports. Docker files were not run in the build sandbox.
