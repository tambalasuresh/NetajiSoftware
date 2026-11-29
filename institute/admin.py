from django.contrib import admin
from .models import (
    Batch,
    Course,
    Expense,
    FeePayment,
    MonthlyFee,
    SalaryAdvance,
    SalaryPayment,
    Staff,
    StaffAttendance,
    Student,
    StudentAttendance,
)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'default_monthly_fee', 'registration_fee', 'duration_months', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name', 'code')


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ('name', 'course', 'timing', 'instructor', 'is_active')
    list_filter = ('course', 'is_active')
    search_fields = ('name', 'course__name')


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('reg_no', 'full_name', 'phone', 'course', 'batch', 'monthly_fee', 'admission_date', 'status')
    list_filter = ('status', 'course', 'batch')
    search_fields = ('reg_no', 'full_name', 'phone', 'parent_name')


@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ('emp_code', 'full_name', 'role', 'department', 'phone', 'monthly_salary', 'status')
    list_filter = ('role', 'status')
    search_fields = ('emp_code', 'full_name', 'phone', 'assigned_subjects')


@admin.register(StudentAttendance)
class StudentAttendanceAdmin(admin.ModelAdmin):
    list_display = ('student', 'date', 'status', 'parent_notified', 'remarks')
    list_filter = ('status', 'date', 'parent_notified')
    search_fields = ('student__full_name', 'student__reg_no')


@admin.register(StaffAttendance)
class StaffAttendanceAdmin(admin.ModelAdmin):
    list_display = ('staff', 'date', 'status', 'check_in', 'check_out', 'remarks')
    list_filter = ('status', 'date')
    search_fields = ('staff__full_name', 'staff__emp_code')


@admin.register(MonthlyFee)
class MonthlyFeeAdmin(admin.ModelAdmin):
    list_display = ('student', 'month', 'fee_type', 'total_fee', 'late_fee', 'discount', 'paid_amount', 'status', 'due_date')
    list_filter = ('month', 'fee_type', 'status')
    search_fields = ('student__full_name', 'student__reg_no')


@admin.register(FeePayment)
class FeePaymentAdmin(admin.ModelAdmin):
    list_display = ('receipt_no', 'monthly_fee', 'amount', 'payment_mode', 'paid_on')
    list_filter = ('payment_mode', 'paid_on')
    search_fields = ('receipt_no', 'monthly_fee__student__full_name')


@admin.register(SalaryAdvance)
class SalaryAdvanceAdmin(admin.ModelAdmin):
    list_display = ('staff', 'month', 'amount', 'advance_date', 'payment_mode')
    list_filter = ('month', 'payment_mode')


@admin.register(SalaryPayment)
class SalaryPaymentAdmin(admin.ModelAdmin):
    list_display = ('slip_no', 'staff', 'month', 'base_salary', 'deduction', 'advance_deducted', 'net_paid', 'paid_on')
    list_filter = ('month', 'payment_mode')


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'amount', 'expense_date', 'payment_mode', 'paid_to')
    list_filter = ('category', 'payment_mode', 'expense_date')
    search_fields = ('title', 'paid_to')
