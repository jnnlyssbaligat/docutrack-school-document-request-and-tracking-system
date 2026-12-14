"""
Views. Each one checks who is signed in, calls portal/services.py, and renders a template.
BACKEND: services.py is the only file that changes when the database is connected; see BACKEND_HANDOFF.md.
"""
import mimetypes

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import services as svc
from .auth import (home_for, login_required, registrar_required, safe_next, sign_in, sign_out,
                   student_required)

FAQS = [
    ("Getting started", [
        ("How do I get an account?", "Accounts are created by the school administrator. If you are a student or alumnus and cannot log in, contact the Registrar's Office."),
        ("I forgot my password. What do I do?", "Choose Forgot Password on the login page. A one-time password (OTP) is sent to your registered email before you can set a new password."),
    ]),
    ("Requesting a document", [
        ("How do I request a document?", "Log in, choose New Request, select the document, enter the details, upload the requirements and submit."),
        ("Which documents can I request?", "Transcript of Records, Honorable Dismissal, Certificate of Enrollment, Certificate of Good Moral Character, Certification of Grades, Certification of Units Earned, Certificate of Graduation, Certified True Copy of Diploma and Certificate of English as Medium of Instruction. The exact requirements and fee are shown when you select a document."),
        ("Do I pay when I submit?", "No. Payment is made after the Registrar approves your request. The status then changes to To Pay and you have 7 days to pay."),
        ("What happens if I do not pay within 7 days?", "The request is cancelled automatically. You may file a new request."),
        ("Can I cancel a request?", "Yes. You can cancel a request while its status is Pending, Needs Additional Requirements or To Pay. After payment, please contact the Registrar's Office."),
        ("What is an expedited request?", "An expedited request is prepared ahead of the regular queue. It adds a fee that is paid together with the document fee after approval."),
    ]),
    ("Tracking and claiming", [
        ("How will I know the status of my request?", "Open My Requests to see the status. You also receive an email and an SMS each time the status changes."),
        ("The Registrar asked for more requirements. What now?", "Open the request and choose Upload requirements. After you upload, the request returns to Pending for review."),
        ("How do I claim my document?", "When the status is Ready for Release, open the claim slip and present it, with a valid ID, at the Registrar's Office."),
    ]),
]


# ---------- shared / public ----------
def landing(request):
    return render(request, "public/landing.html")


def login_view(request):
    if request.me:
        return redirect(home_for(request.me))
    error, username = None, ""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        try:
            user = svc.authenticate(username, request.POST.get("password", ""))
        except svc.ServiceError as e:
            user, error = None, str(e)
        else:
            if not user:
                error = "The username or password is not correct."
        if user:
            sign_in(request, user)
            return redirect(safe_next(request, user))
    return render(request, "public/login.html", {"error": error, "username": username,
                                                "next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    sign_out(request)
    messages.success(request, "You have been logged out.")
    return redirect("login")


def password_change(request):
    """Three steps held in the session: 1 request code, 2 enter code, 3 new password."""
    me, state, error = request.me, request.session.get("pw"), None
    if request.GET.get("restart") or (state and me and state.get("uid") != me["id"]):
        request.session.pop("pw", None)
        state = None
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "send":
                ident = request.POST.get("identifier") or (state or {}).get("ident", "")
                if not me and not ident.strip():
                    raise svc.ServiceError("Please enter your username or registered email.")
                user = me or svc.find_user(ident)
                uid = user["id"] if user else ""
                if state and uid and state.get("uid") == uid and svc.otp_cooldown(uid):
                    raise svc.ServiceError("Please wait %d seconds before asking for another code." % svc.otp_cooldown(uid))
                if user:
                    svc.send_otp(user)
                request.session["pw"] = state = {"uid": uid, "stage": "otp", "ident": "" if me else ident,
                                                 "hint": svc.mask_email(user["email"]) if user else "the registered email"}
            elif action == "verify" and state and state["stage"] == "otp":
                if not state["uid"]:
                    raise svc.ServiceError("That code is not correct.")
                svc.verify_otp(state["uid"], "".join(request.POST.get(f"d{i}", "") for i in range(6)) or request.POST.get("code", ""))
                state["stage"] = "new"
                request.session["pw"] = state
            elif action == "save" and state and state["stage"] == "new":
                svc.set_password(state["uid"], request.POST.get("password"), request.POST.get("confirm"))
                request.session.pop("pw", None)
                messages.success(request, "Your password was changed. Please use it the next time you log in.")
                return redirect(home_for(me) if me else "login")
        except svc.ServiceError as e:
            error = str(e)
    step = {"otp": 1, "new": 2}.get(state["stage"], 0) if state else 0
    return render(request, "public/password_change.html", {
        "step": step, "error": error, "state": state,
        "email_hint": svc.mask_email(me["email"]) if me else "",
        "cooldown": svc.otp_cooldown(state["uid"]) if state and state.get("uid") else 0,
        "cancel_url": home_for(me) if me else "/login/"})


def help_page(request):
    if request.me and request.me["role"] == "registrar":
        return redirect("registrar_dashboard")
    return render(request, "public/help.html", {"faqs": FAQS})


def privacy(request):
    return render(request, "public/privacy.html")


@login_required
def download_file(request, ref, idx):
    found = svc.get_upload_path(ref, idx, request.me)
    if not found:
        raise Http404
    path, name = found
    resp = FileResponse(open(path, "rb"), content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")
    resp["Content-Disposition"] = f'inline; filename="{name}"'
    return resp


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


# ---------- student / alumni ----------
def _mine(request, ref):
    r = svc.get_request(ref, request.me["id"])
    if not r:
        raise Http404
    return r


@student_required
def student_dashboard(request):
    rows = svc.list_requests(request.me["id"])
    return render(request, "student/dashboard.html", {
        "counts": svc.counts(rows), "recent": rows[:4], "total": len(rows),
        "to_pay": [r for r in rows if r["status"] == "To Pay"],
        "attention": [r for r in rows if r["status"] == "Needs Additional Requirements"],
        "ready": [r for r in rows if r["status"] == "Ready for Release"]})


@student_required
def new_request(request):
    me = request.me
    ctx = {"doc_types": svc.documents_for(me), "similar": svc.similar_active_requests(me["id"]),
           "form": {"doc": request.GET.get("doc", ""), "purpose": "", "expedited": False}}
    if request.method == "POST":
        doc = svc.get_document(request.POST.get("doc") or 0)
        ctx["form"] = {"doc": request.POST.get("doc", ""), "purpose": request.POST.get("purpose", ""),
                       "expedited": bool(request.POST.get("expedited"))}
        try:
            if not doc:
                raise svc.ServiceError("Please select a document.")
            needed = svc.applicable_requirements(doc, me["kind"])
            files = {q: request.FILES[f"req_{k}"] for k, q in enumerate(needed) if f"req_{k}" in request.FILES}
            ref = svc.create_request(me, doc["id"], request.POST.get("purpose"), request.POST.get("expedited"), files,
                                     request.POST.get("last_school_year", ""), request.POST.get("program", ""))
            return redirect("student_submitted", ref=ref)
        except svc.ServiceError as e:
            ctx["error"] = str(e)
    return render(request, "student/new_request.html", ctx)


@student_required
def submitted(request, ref):
    return render(request, "student/submitted.html", {"r": _mine(request, ref)})


@student_required
def my_requests(request):
    return render(request, "student/my_requests.html", {"rows": svc.list_requests(request.me["id"])})


@student_required
def request_detail(request, ref):
    return render(request, "student/request_detail.html", {"r": _mine(request, ref)})


@student_required
def upload_more(request, ref):
    r = _mine(request, ref)
    if r["status"] != "Needs Additional Requirements":
        messages.info(request, "This request does not need additional requirements.")
        return redirect("request_detail", ref=ref)
    wanted = r["flagged"] or r["requirements"]
    error = None
    if request.method == "POST":
        files = {q: request.FILES[f"req_{k}"] for k, q in enumerate(wanted) if f"req_{k}" in request.FILES}
        try:
            svc.add_uploads(ref, request.me, files, request.POST.get("note", ""))
            messages.success(request, "Your requirements were sent to the Registrar. The request is Pending review again.")
            return redirect("request_detail", ref=ref)
        except svc.ServiceError as e:
            error = str(e)
    return render(request, "student/upload_more.html", {"r": r, "wanted": wanted, "error": error})


@student_required
@require_POST
def cancel_request(request, ref):
    try:
        svc.cancel_request(ref, request.me, request.POST.get("reason", ""))
        messages.success(request, "Your request was cancelled.")
    except svc.ServiceError as e:
        messages.error(request, str(e))
    return redirect("request_detail", ref=ref)


@student_required
def payment(request, ref):
    r = _mine(request, ref)
    if r["status"] != "To Pay":
        messages.info(request, "This request is not waiting for payment.")
        return redirect("request_detail", ref=ref)
    error = None
    if request.method == "POST":
        try:
            svc.pay(ref, request.me, request.POST.get("method"))
            return redirect("student_receipt", ref=ref)
        except svc.ServiceError as e:
            error = str(e)
    return render(request, "student/payment.html", {"r": r, "methods": svc.PAYMENT_METHODS, "error": error})


@student_required
def receipt(request, ref):
    r = _mine(request, ref)
    if not r["payment"]:
        raise Http404
    return render(request, "student/receipt.html", {"r": r, "pay": r["payment"]})


@student_required
def claim_slip(request, ref):
    r = _mine(request, ref)
    if r["status"] != "Ready for Release":
        messages.info(request, "The claim slip is available when the document is Ready for Release.")
        return redirect("request_detail", ref=ref)
    return render(request, "student/claim_slip.html", {"r": r})


@student_required
def payments(request):
    return render(request, "student/payments.html", {"rows": svc.list_payments(request.me["id"])})


@student_required
def profile(request):
    error = None
    if request.method == "POST":
        try:
            svc.update_mobile(request.me["id"], request.POST.get("mobile", ""))
            messages.success(request, "Your mobile number was updated.")
            return redirect("profile")
        except svc.ServiceError as e:
            error = str(e)
    return render(request, "student/profile.html", {"error": error})


# ---------- registrar ----------
@registrar_required
def registrar_dashboard(request):
    rows = svc.list_requests()
    return render(request, "registrar/dashboard.html", {
        "counts": svc.counts(rows), "total": len(rows),
        "pending": [r for r in rows if r["status"] == "Pending"][:5],
        "ready": [r for r in rows if r["status"] == "Ready for Release"][:5]})


@registrar_required
def queue(request):
    rows = svc.list_requests()
    return render(request, "registrar/queue.html", {"rows": rows, "counts": svc.counts(rows),
                                                    "documents": svc.list_documents()})


def _any(ref):
    r = svc.get_request(ref)
    if not r:
        raise Http404
    return r


@registrar_required
def review(request, ref):
    return render(request, "registrar/review.html", {"r": _any(ref)})


@registrar_required
@require_POST
def update_status(request, ref):
    try:
        svc.registrar_update(ref, request.me, request.POST.get("action"), request.POST.get("comment", ""),
                             request.POST.getlist("flagged"))
        messages.success(request, "Status updated. The requester was notified by email and SMS.")
    except svc.ServiceError as e:
        messages.error(request, str(e))
    return redirect("review", ref=ref)


@registrar_required
def release_desk(request):
    q = request.GET.get("ref", "").strip()
    rows = svc.list_requests()
    found = next((r for r in rows if r["ref"].lower() == q.lower()), None) if q else None
    return render(request, "registrar/release_desk.html", {"q": q, "found": found,
                  "ready": [r for r in rows if r["status"] == "Ready for Release"]})


@registrar_required
@require_POST
def release_confirm(request):
    ref = request.POST.get("ref", "")
    try:
        if not request.POST.get("id_checked"):
            raise svc.ServiceError("Please confirm that you checked the requester's valid ID.")
        svc.release(ref, request.me)
        messages.success(request, f"{ref} was marked as Released.")
        return redirect("release_desk")
    except svc.ServiceError as e:
        messages.error(request, str(e))
    return redirect(f"/registrar/release/?ref={ref}")


@registrar_required
def registrar_payments(request):
    return render(request, "registrar/payments.html", {"rows": svc.list_payments()})
