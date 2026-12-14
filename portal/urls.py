from django.urls import path
from . import views as v

urlpatterns = [
    # shared / public
    path("", v.landing, name="landing"),
    path("login/", v.login_view, name="login"),
    path("logout/", v.logout_view, name="logout"),
    path("password/change/", v.password_change, name="password_change"),
    path("help/", v.help_page, name="help"),
    path("privacy/", v.privacy, name="privacy"),
    path("files/<str:ref>/<int:idx>/", v.download_file, name="download_file"),

    # student / alumni
    path("student/", v.student_dashboard, name="student_dashboard"),
    path("student/new/", v.new_request, name="new_request"),
    path("student/requests/", v.my_requests, name="my_requests"),
    path("student/requests/<str:ref>/", v.request_detail, name="request_detail"),
    path("student/requests/<str:ref>/submitted/", v.submitted, name="student_submitted"),
    path("student/requests/<str:ref>/upload/", v.upload_more, name="upload_more"),
    path("student/requests/<str:ref>/cancel/", v.cancel_request, name="cancel_request"),
    path("student/requests/<str:ref>/pay/", v.payment, name="payment"),
    path("student/requests/<str:ref>/receipt/", v.receipt, name="student_receipt"),
    path("student/requests/<str:ref>/claim-slip/", v.claim_slip, name="claim_slip"),
    path("student/payments/", v.payments, name="payments"),
    path("student/profile/", v.profile, name="profile"),

    # registrar
    path("registrar/", v.registrar_dashboard, name="registrar_dashboard"),
    path("registrar/queue/", v.queue, name="queue"),
    path("registrar/queue/<str:ref>/", v.review, name="review"),
    path("registrar/queue/<str:ref>/update/", v.update_status, name="update_status"),
    path("registrar/release/", v.release_desk, name="release_desk"),
    path("registrar/release/confirm/", v.release_confirm, name="release_confirm"),
    path("registrar/payments/", v.registrar_payments, name="registrar_payments"),
]
