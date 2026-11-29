from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    # A. Students / Admissions
    path('students/', views.student_list, name='student_list'),
    path('students/new/', views.student_create, name='student_create'),
    path('students/<int:pk>/', views.student_detail, name='student_detail'),
    path('students/<int:pk>/edit/', views.student_edit, name='student_edit'),
    path('students/<int:pk>/delete/', views.student_delete, name='student_delete'),
    # Courses & Batches
    path('courses/', views.course_list, name='course_list'),
    path('courses/new/', views.course_create, name='course_create'),
    path('courses/<int:pk>/edit/', views.course_edit, name='course_edit'),
    path('courses/<int:pk>/delete/', views.course_delete, name='course_delete'),
    path('batches/new/', views.batch_create, name='batch_create'),
    path('batches/<int:pk>/edit/', views.batch_edit, name='batch_edit'),
    path('batches/<int:pk>/delete/', views.batch_delete, name='batch_delete'),
    # D. Staff Directory, Payroll & Salary Slips
    path('staff/', views.staff_list, name='staff_list'),
    path('staff/new/', views.staff_create, name='staff_create'),
    path('staff/<int:pk>/edit/', views.staff_edit, name='staff_edit'),
    path('staff/<int:pk>/delete/', views.staff_delete, name='staff_delete'),
    path('staff/payroll/', views.staff_payroll, name='staff_payroll'),
    path('staff/<int:pk>/pay-salary/', views.staff_pay_salary, name='staff_pay_salary'),
    path('staff/salary-slip/<int:pk>/', views.salary_slip, name='salary_slip'),
    # C. Attendance & Absence Notifications
    path('attendance/students/', views.student_attendance, name='student_attendance'),
    path('attendance/students/<int:pk>/notify/', views.notify_parent_absence, name='notify_parent_absence'),
    path('attendance/staff/', views.staff_attendance, name='staff_attendance'),
    # B. Monthly Fees, Reminders & Receipts
    path('fees/', views.fee_list, name='fee_list'),
    path('fees/generate/', views.fee_generate, name='fee_generate'),
    path('fees/<int:pk>/', views.fee_detail, name='fee_detail'),
    path('fees/<int:pk>/pay/', views.fee_pay, name='fee_pay'),
    path('fees/<int:pk>/adjust/', views.fee_adjust, name='fee_adjust'),
    path('fees/<int:pk>/remind/', views.fee_remind, name='fee_remind'),
    path('receipts/<int:pk>/', views.payment_receipt, name='payment_receipt'),
    # E. Finance & Expenses
    path('finance/', views.finance_dashboard, name='finance_dashboard'),
    path('finance/expenses/new/', views.expense_create, name='expense_create'),
    path('finance/expenses/<int:pk>/edit/', views.expense_edit, name='expense_edit'),
    path('finance/expenses/<int:pk>/delete/', views.expense_delete, name='expense_delete'),
    # F. Reports
    path('reports/', views.reports_center, name='reports_center'),
]
