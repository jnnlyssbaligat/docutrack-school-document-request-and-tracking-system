from django.conf import settings

from . import services

TRACKER_STEPS = ["Submitted", "Approved (To Pay)", "Paid (Processing)", "Ready for Release", "Released"]


def site(request):
    me = getattr(request, "me", None)
    role = me["role"] if me else None
    return {
        "SYSTEM_NAME": settings.SYSTEM_NAME,
        "INSTITUTION_NAME": settings.INSTITUTION_NAME,
        "CONTACT": settings.CONTACT,
        "SOCIAL_LINKS": settings.SOCIAL_LINKS,
        "ROLE": role,
        "ME": me,
        "TRACKER_STEPS": TRACKER_STEPS,
        "FOOTER_DOCS": services.list_documents()[:5],
        # pages that exist for everybody extend the app layout when signed in, the public one otherwise
        "LAYOUT": "layout_app.html" if me else "layout_public.html",
        "HOME_URL": ("/registrar/" if role == "registrar" else "/student/") if me else "/",
    }
