# DocuTrack: A Web-Based School Document Request and Tracking System with SMS Notification

> Final project for **Python Programming 2** | Group 5 | BSIT 3.8 | National Teachers College | December 2026

DocuTrack is a Django full-stack web system that lets students and alumni request school documents online, upload the required files, pay the fee (simulated), and track the status of each request. Registrar staff get a dashboard to receive, review, approve and release requests, with an audit trail and a digital claim slip. Email and SMS messages tell the requester when something changes.

## Features

**Student / Alumni**
- [x] Role-based login and an email one-time password (OTP) to change the password
- [x] Four-step request: choose document, details, requirements checklist, review
- [x] File upload (PDF, JPG, PNG, up to 5 MB each) and a duplicate request warning
- [x] Request tracking with seven statuses and a reference number
- [x] Simulated payment with a receipt, due within seven days
- [x] Digital claim slip, with the reference number as the claim code
- [x] Email and SMS notifications

**Registrar Staff**
- [x] Dashboard and request queue with filters and search
- [x] Review of uploaded requirements, then approve or ask for more requirements
- [x] Status updates, Release Desk and Payment Records
- [x] Audit trail of staff actions that cannot be edited or deleted

**Admin** (through Django's administration site)
- [x] User account groups (Student, Alumni, Registrar Staff)
- [x] Portal profile (institution name, contact details and logo)
- [x] Document type fees

**Statuses:** Pending, Needs Additional Requirements, To Pay, Processing, Ready for Release, Released, Cancelled.

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| Framework | Django (Model-View-Template) |
| Database | SQLite3 |
| Front end | HTML, CSS, JavaScript |
| Notifications | Email and SMS through third-party APIs |
| Version control | Git and GitHub |

## Getting Started

```bash
# 1. Clone the repository
git clone https://github.com/jnnlyssbaligat/docutrack-school-document-request-and-tracking-system.git
cd docutrack-school-document-request-and-tracking-system

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your environment file and fill in the values
copy .env.example .env         # Windows
# cp .env.example .env         # macOS / Linux

# 5. Set up the database
python manage.py migrate

# 6. Create the Admin account
python manage.py createsuperuser

# 7. Run the development server
python manage.py runserver
```

Open http://127.0.0.1:8000/ in your browser.

### Creating the other accounts

The system has no seed data. After step 7:

1. Log in to the Django administration site at `/admin/` with the Admin account.
2. Add the portal profile (institution name, contact details, logo).
3. Add the document types and their fees.
4. Add the Student/Alumni and Registrar Staff users and assign each to its user account group.

## Configuration

Settings are read from `.env`. Never commit this file. See `.env.example` for the full list of names.

| Setting | Purpose |
|---|---|
| `SECRET_KEY` | Django secret key |
| `DEBUG` | `True` for development only |
| Email settings | Email service credentials (OTP and notifications) |
| SMS settings | SMS service credentials |

## Running the Tests

```bash
python manage.py test
```

## Test Accounts (fictional)

| Role | Username | Password |
|---|---|---|
| Student / Alumni | *(your username)* | Provided on request |
| Registrar Staff | *(your username)* | Provided on request |
| Admin | *(your username)* | Provided on request |

Accounts are created in the Django administration site. Use development-only passwords and never commit real credentials, API keys or real personal data.

## Limitations

- Payment is simulated, so no real money moves.
- SMS depends on a third-party provider.
- The system is not connected to a real school database, and all data is fictional.
- Scope: selected Registrar document requests, from request to release.

## Team

| Member | Role |
|---|---|
| Baligat, Jenna Alyssa | Project Manager and Front-End Developer |
| Habitan, Mark | Lead Developer (back end, database, API) |
| Milo, Mark James | Systems Analyst and UI/UX Designer (wireframes, diagrams) |
| Melitante, Joezainne | Documentation Lead and QA Analyst |
| Belamide, Ashley Nicole | Data, Security and Ethics Lead |

**Instructor:** Mr. Warren A. Andes

##
