from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path
from core import views as core_views
from billing import views as billing_views
from workspace import views as ws_views
from workspace import online_exam_views as oe_views

urlpatterns = [
    path('admin/', admin.site.urls),

    # Public & Auth
    path('', core_views.landing, name='landing'),
    path('register/', core_views.register_institute, name='register_institute'),
    path('login/', core_views.login_view, name='login'),
    path('logout/', core_views.logout_view, name='logout'),

    # Onboarding Flow
    path('onboarding/needs/', core_views.onboarding_needs, name='onboarding_needs'),
    path('onboarding/activate/', core_views.onboarding_activate, name='onboarding_activate'),

    # Billing & Monthly Subscriptions
    path('billing/', billing_views.billing_overview, name='billing_overview'),
    path('billing/checkout/', billing_views.billing_checkout, name='billing_checkout'),
    path('billing/invoice/<int:invoice_id>/', billing_views.invoice_detail, name='invoice_detail'),

    # Institute Workspace
    path('app/', ws_views.dashboard, name='workspace_dashboard'),
    path('app/switch/<int:institute_id>/', core_views.switch_institute, name='switch_institute'),
    path('app/needs/', billing_views.manage_needs, name='manage_needs'),
    path('app/team/', core_views.team_list, name='team_list'),
    path('app/team/<int:membership_id>/toggle/', core_views.team_toggle, name='team_toggle'),

    # Workspace Modules
    path('app/courses/', ws_views.courses_list, name='courses_list'),
    path('app/students/', ws_views.students_list, name='students_list'),
    path('app/students/<int:student_id>/', ws_views.student_detail, name='student_detail'),
    path('app/fees/', ws_views.fees_list, name='fees_list'),
    path('app/fees/<int:fee_id>/receipt/', ws_views.fee_receipt, name='fee_receipt'),
    path('app/attendance/', ws_views.attendance_view, name='attendance_view'),
    path('app/staff/', ws_views.staff_list, name='staff_list'),
    path('app/finance/', ws_views.finance_view, name='finance_view'),
    path('app/reports/', ws_views.reports_view, name='reports_view'),
    path('app/exams/', ws_views.exams_list, name='exams_list'),
    path('app/exams/<int:exam_id>/', ws_views.exam_detail, name='exam_detail'),
    path('app/exams/<int:exam_id>/paper/<int:paper_id>/print/', ws_views.exam_question_paper_print, name='exam_question_paper_print'),
    path('app/exams/<int:exam_id>/student/<int:student_id>/', ws_views.exam_report_card, name='exam_report_card'),
    path('app/custom-needs/', ws_views.custom_needs_list, name='custom_needs_list'),
    path('app/custom-needs/<int:need_id>/', ws_views.custom_need_detail, name='custom_need_detail'),
    path('app/custom-needs/<int:need_id>/fields/', ws_views.custom_need_fields, name='custom_need_fields'),
    path('app/subfields/', ws_views.module_subfields_view, name='module_subfields'),

    # Student Online Exam Portal (Coaching CBT)
    path('online-exam/', oe_views.online_exam_lookup, name='online_exam_lookup'),
    path('online-exam/<str:institute_code>/', oe_views.online_exam_portal, name='online_exam_portal'),
    path('online-exam/<str:institute_code>/attempt/<int:paper_id>/', oe_views.online_exam_attempt, name='online_exam_attempt'),
    path('online-exam/<str:institute_code>/result/<int:attempt_id>/', oe_views.online_exam_result, name='online_exam_result'),

    # SaaS Platform Operator Console
    path('platform/', billing_views.platform_dashboard, name='platform_dashboard'),
    path('platform/invoice/<int:invoice_id>/', billing_views.platform_invoice_action, name='platform_invoice_action'),
    path('platform/institute/<int:institute_id>/', billing_views.platform_institute_action, name='platform_institute_action'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
