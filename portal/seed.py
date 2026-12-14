"""
Starting data: the sample accounts and requests, so every screen has something to show.

BACKEND: delete this file when the models and the Django admin are in place.
Run `python manage.py reset_demo` to restore this data at any time.
"""
import shutil
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.utils import timezone

DOCUMENTS = [
    {"id": 1, "name": "Transcript of Records", "fee": 150, "expedited_fee": 100, "days": 7,
     "desc": "Official record of all subjects taken and grades earned.",
     "requirements": [
         {"name": "Request letter or form"},
         {"name": "Valid school ID or government ID (front and back)"},
         {"name": "Clearance", "alumni_only": True}]},
    {"id": 2, "name": "Honorable Dismissal", "fee": 200, "expedited_fee": 100, "days": 10,
     "desc": "Transfer credential for students moving to another school.",
     "requirements": [
         {"name": "Request letter addressed to the Registrar"},
         {"name": "Valid school ID or government ID (front and back)"},
         {"name": "Signed clearance form"},
         {"name": "Notice of admission from the receiving school"}]},
    {"id": 3, "name": "Certificate of Enrollment", "fee": 50, "expedited_fee": 50, "days": 3,
     "desc": "Proof that you are currently enrolled.",
     "requirements": [{"name": "Valid school ID (front and back)"}]},
    {"id": 4, "name": "Certificate of Good Moral Character", "fee": 80, "expedited_fee": 50, "days": 5,
     "desc": "Certifies good conduct while enrolled.",
     "requirements": [{"name": "Valid school ID (front and back)"}, {"name": "Clearance"}]},
    {"id": 5, "name": "Certification of Grades", "fee": 60, "expedited_fee": 50, "days": 3,
     "desc": "Grades for a specific term.",
     "requirements": [{"name": "Valid school ID (front and back)"}]},
    {"id": 6, "name": "Certification of Units Earned", "fee": 70, "expedited_fee": 50, "days": 3,
     "desc": "Number of units earned or credited toward your program.",
     "requirements": [{"name": "Valid school ID (front and back)"}]},
    {"id": 7, "name": "Certificate of Graduation", "fee": 100, "expedited_fee": 80, "days": 5,
     "desc": "Certifies that you completed your degree program.",
     "requirements": [{"name": "Valid government ID (front and back)"}, {"name": "Request letter or form"}]},
    {"id": 8, "name": "Certified True Copy of Diploma", "fee": 120, "expedited_fee": 80, "days": 7,
     "desc": "Certified copy of the graduate's diploma.",
     "requirements": [{"name": "Valid government ID (front and back)"}, {"name": "Copy of diploma"}, {"name": "Request letter or form"}]},
    {"id": 9, "name": "Certificate of English as Medium of Instruction", "fee": 100, "expedited_fee": 80, "days": 5,
     "desc": "States that English was the medium of instruction in your program.",
     "requirements": [{"name": "Valid government ID (front and back)"}, {"name": "Request letter or form"}]},
]

PW_STUDENT, PW_REGISTRAR = "Student@123", "Registrar@123"

# (id, username, password, role, name, school_id, kind, program, email, mobile, last_school_year)
USERS = [
    ("u1", "student", PW_STUDENT, "student", "Juan Dela Cruz", "2023-00123", "Student", "BSIT 3", "juan.delacruz@example.edu", "0917 123 4567", ""),
    ("u2", "alumni", "Alumni@123", "student", "Ana Reyes", "2019-00457", "Alumni", "BSED 2023", "ana.reyes@example.com", "0918 222 3344", "2022-2023"),
    ("u3", "newstudent", PW_STUDENT, "student", "Bea Lopez", "2024-00555", "Student", "BSN 1", "bea.lopez@example.edu", "0920 555 0101", ""),
    ("r1", "registrar", PW_REGISTRAR, "registrar", "Maria Santos", "STAFF-014", "Staff", "Registrar's Office", "maria.santos@example.edu", "0917 000 1414", ""),
    # requesters without a login (they only appear in the registrar's queue)
    ("u4", None, None, "student", "Carlo Mendoza", "2022-00890", "Student", "BSBA 2", "carlo.mendoza@example.edu", "0921 100 2001", ""),
    ("u5", None, None, "student", "Liza Navarro", "2018-00211", "Alumni", "BSIT 2022", "liza.navarro@example.com", "0922 100 2002", "2021-2022"),
    ("u6", None, None, "student", "Mark Villanueva", "2021-00654", "Student", "BSCS 4", "mark.villanueva@example.edu", "0923 100 2003", ""),
    ("u7", None, None, "student", "Grace Lim", "2023-00312", "Student", "BSIT 3", "grace.lim@example.edu", "0924 100 2004", ""),
    ("u8", None, None, "student", "Paolo Cruz", "2022-00145", "Student", "BSBA 3", "paolo.cruz@example.edu", "0925 100 2005", ""),
    ("u9", None, None, "student", "Rhea Santos", "2020-00781", "Alumni", "BSED 2024", "rhea.santos@example.com", "0926 100 2006", "2023-2024"),
]

# ref number, user, doc id, purpose, final status, expedited, days ago: filed / approved / paid / ready / released, receipt no., remark
# status is one of: Pending, Needs, To Pay, Processing, Ready, Released, Cancelled
REQUESTS = [
    (145, "u1", 1, "Employment", "Pending", False, dict(filed=1), None, ""),
    (139, "u1", 3, "Scholarship application", "To Pay", False, dict(filed=5, approved=4), None, "Approved. Please pay within 7 days."),
    (131, "u1", 5, "Transfer", "Needs", False, dict(filed=10), None, "The photo of your ID is blurry. Please upload a clear copy of the front and back."),
    (118, "u1", 4, "Internship", "Processing", True, dict(filed=13, approved=12, paid=11), 51, ""),
    (102, "u1", 1, "Board exam", "Ready", False, dict(filed=17, approved=16, paid=15, ready=3), 44, "Claim at the Registrar's Office, window 2."),
    (77, "u1", 3, "SSS", "Released", False, dict(filed=30, approved=29, paid=29, ready=26, released=24), 30, ""),
    (64, "u1", 5, "Scholarship", "Cancelled", False, dict(filed=36, cancelled=35), None, "Cancelled by the requester."),
    (146, "u2", 8, "Abroad application", "Pending", True, dict(filed=2), None, ""),
    (142, "u2", 2, "Transfer to another school", "To Pay", False, dict(filed=4, approved=3), None, "Approved. Please pay within 7 days."),
    (108, "u2", 7, "Employment", "Released", False, dict(filed=22, approved=21, paid=20, ready=17, released=15), 36, ""),
    (144, "u4", 3, "PWD discount", "Pending", False, dict(filed=2), None, ""),
    (140, "u5", 1, "Job application", "Processing", False, dict(filed=8, approved=7, paid=6), 49, ""),
    (137, "u8", 6, "Board exam", "Processing", False, dict(filed=7, approved=6, paid=5), 50, ""),
    (136, "u6", 4, "Scholarship", "To Pay", False, dict(filed=9, approved=5), None, "Approved. Please pay within 7 days."),
    (125, "u7", 5, "Transfer", "Ready", False, dict(filed=11, approved=10, paid=9, ready=2), 47, ""),
    (99, "u8", 3, "Bank requirement", "Released", False, dict(filed=21, approved=20, paid=20, ready=18, released=17), 28, ""),
    (90, "u9", 1, "Scholarship", "Cancelled", False, dict(filed=24, approved=23, cancelled=16), None, "Not paid within 7 days (automatic cancellation)."),
]
STATUS = {"Needs": "Needs Additional Requirements", "Ready": "Ready for Release"}
METHODS = ["GCash", "Maya", "Credit / Debit card", "Online banking"]


def _pdf(text):
    """A tiny valid one-page PDF (no libraries needed) used for the sample uploads."""
    text = text.replace("(", "[").replace(")", "]")
    content = f"BT /F1 16 Tf 60 740 Td (Sample uploaded file) Tj 0 -28 Td /F1 12 Tf ({text}) Tj ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            f"<< /Length {len(content)} >>\nstream\n{content}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out)); out += f"{i} 0 obj\n{o}\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offs)
    out += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n"
    return out.encode("latin-1", "replace")


def build():
    now = timezone.localtime().replace(tzinfo=None, microsecond=0)
    docs = {d["id"]: d for d in DOCUMENTS}

    def at(days_ago, hour=10, minute=0):
        return (now - timedelta(days=days_ago)).replace(hour=hour, minute=minute).isoformat(timespec="minutes")

    users = {}
    for uid, uname, pw, role, name, sid, kind, prog, email, mobile, lsy in USERS:
        users[uid] = {"id": uid, "username": uname, "password": make_password(pw) if pw else "", "role": role,
                      "name": name, "school_id": sid, "kind": kind, "program": prog, "email": email,
                      "mobile": mobile, "last_school_year": lsy, "institution": settings.INSTITUTION_NAME}

    media = settings.MEDIA_ROOT / "uploads"
    if media.exists():
        shutil.rmtree(media)

    reqs, max_ref, max_rc = {}, 0, 0
    for n, uid, did, purpose, st, exp, d, rc, remark in REQUESTS:
        ref = f"REQ-2026-{n:06d}"
        doc, u = docs[did], users[uid]
        fee = doc["fee"] + (doc["expedited_fee"] if exp else 0)
        status = STATUS.get(st, st)
        uploads = []
        for q in doc["requirements"]:
            if q.get("alumni_only") and u["kind"] != "Alumni":
                continue
            fname = q["name"].split("(")[0].strip().lower().replace(" ", "-") + ".pdf"
            rel = f"uploads/{ref}/{len(uploads)+1}-{fname}"
            (settings.MEDIA_ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (settings.MEDIA_ROOT / rel).write_bytes(_pdf(f"{q['name']} - {ref}"))
            uploads.append({"req": q["name"], "filename": fname, "path": rel, "uploaded_at": at(d["filed"], 9, 30)})
        ev = [{"at": at(d["filed"], 9, 30), "actor": u["name"], "text": "Request submitted."}]
        due, flagged = None, []
        if "approved" in d:
            ev.append({"at": at(d["approved"], 14), "actor": "Maria Santos", "text": "Approved. Status changed to To Pay."})
            due = (now - timedelta(days=d["approved"])).date() + timedelta(days=settings.PAYMENT_WINDOW_DAYS)
        pay = None
        if "paid" in d:
            pay = {"receipt": f"RCPT-2026-{rc:06d}", "method": METHODS[n % 2], "paid_at": at(d["paid"], 11, 15), "amount": fee}
            ev.append({"at": at(d["paid"], 11, 15), "actor": u["name"], "text": f"Payment of PHP {fee}.00 received. Status changed to Processing."})
        if "ready" in d:
            ev.append({"at": at(d["ready"], 15), "actor": "Maria Santos", "text": "Document ready. Status changed to Ready for Release."})
        if "released" in d:
            ev.append({"at": at(d["released"], 10, 40), "actor": "Maria Santos", "text": "Document released to the requester."})
        if st == "Needs":
            ev.append({"at": at(8, 13), "actor": "Maria Santos", "text": "Additional requirements requested: " + remark})
            flagged = [uploads[0]["req"]]
        if "cancelled" in d:
            who = "System" if "automatic" in remark else u["name"]
            ev.append({"at": at(d["cancelled"], 9), "actor": who, "text": "Request cancelled. " + remark})
        reqs[ref] = {"ref": ref, "user_id": uid, "doc_id": did, "purpose": purpose, "status": status,
                     "expedited": exp, "fee": fee, "filed_at": at(d["filed"], 9, 30),
                     "due": due.isoformat() if due else None, "remarks": remark,
                     "last_school_year": u["last_school_year"], "program": u["program"],
                     "uploads": uploads, "flagged": flagged, "events": ev, "payment": pay}
        max_ref, max_rc = max(max_ref, n), max(max_rc, rc or 0)

    from . import store
    store.write({"meta": {"req_seq": max_ref, "rcpt_seq": max_rc, "built": now.isoformat()},
                 "documents": DOCUMENTS, "users": users, "requests": reqs, "otps": {}})
