from django import forms
from .models import (
    Batch,
    Course,
    Expense,
    FeePayment,
    MonthlyFee,
    SalaryAdvance,
    SalaryPayment,
    Staff,
    Student,
)


BASE_INPUT = (
    'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 '
    'placeholder-slate-400 shadow-xs transition focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20'
)
BASE_SELECT = (
    'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 '
    'shadow-xs transition focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20'
)
BASE_FILE = (
    'block w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-700 '
    'file:mr-3 file:rounded-md file:border-0 file:bg-indigo-50 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-indigo-700 hover:file:bg-indigo-100'
)


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ['name', 'code', 'default_monthly_fee', 'registration_fee', 'duration_months', 'schedule', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'e.g. Full Stack Web Development'}),
            'code': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'e.g. FSWD'}),
            'default_monthly_fee': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'registration_fee': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'duration_months': forms.NumberInput(attrs={'class': BASE_INPUT, 'min': '1', 'max': '60'}),
            'schedule': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'e.g. Mon-Sat • 09:00 AM - 11:00 AM'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
        }


class BatchForm(forms.ModelForm):
    class Meta:
        model = Batch
        fields = ['course', 'name', 'timing', 'instructor', 'is_active']
        widgets = {
            'course': forms.Select(attrs={'class': BASE_SELECT}),
            'name': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'e.g. Morning Batch A'}),
            'timing': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'e.g. Mon-Sat • 09:00 AM - 11:00 AM'}),
            'instructor': forms.Select(attrs={'class': BASE_SELECT}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
        }


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            'reg_no',
            'full_name',
            'phone',
            'email',
            'parent_name',
            'parent_phone',
            'course',
            'batch',
            'batch_timing',
            'admission_fee',
            'monthly_fee',
            'admission_date',
            'status',
            'photo',
            'document',
            'address',
            'notes',
        ]
        widgets = {
            'reg_no': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Auto-generated if left blank'}),
            'full_name': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Student full name'}),
            'phone': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': '+91 98765 43210'}),
            'email': forms.EmailInput(attrs={'class': BASE_INPUT, 'placeholder': 'student@example.com'}),
            'parent_name': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Parent / Guardian name'}),
            'parent_phone': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Parent WhatsApp / SMS number'}),
            'course': forms.Select(attrs={'class': BASE_SELECT}),
            'batch': forms.Select(attrs={'class': BASE_SELECT}),
            'batch_timing': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Auto-filled from batch or course'}),
            'admission_fee': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'monthly_fee': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'admission_date': forms.DateInput(attrs={'class': BASE_INPUT, 'type': 'date'}),
            'status': forms.Select(attrs={'class': BASE_SELECT}),
            'photo': forms.FileInput(attrs={'class': BASE_FILE, 'accept': 'image/*'}),
            'document': forms.FileInput(attrs={'class': BASE_FILE, 'accept': '.pdf,image/*,.doc,.docx'}),
            'address': forms.Textarea(attrs={'class': BASE_INPUT, 'rows': 2, 'placeholder': 'Residential address'}),
            'notes': forms.Textarea(attrs={'class': BASE_INPUT, 'rows': 2, 'placeholder': 'Optional admission remarks'}),
        }


class StaffForm(forms.ModelForm):
    class Meta:
        model = Staff
        fields = [
            'emp_code',
            'full_name',
            'role',
            'department',
            'assigned_subjects',
            'phone',
            'email',
            'monthly_salary',
            'join_date',
            'photo',
            'status',
        ]
        widgets = {
            'emp_code': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Auto-generated if left blank'}),
            'full_name': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Staff / Teacher full name'}),
            'role': forms.Select(attrs={'class': BASE_SELECT}),
            'department': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'e.g. Computer Science, Accounts'}),
            'assigned_subjects': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'e.g. Python, Django, SQL'}),
            'phone': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': '+91 98765 43210'}),
            'email': forms.EmailInput(attrs={'class': BASE_INPUT, 'placeholder': 'staff@institute.edu'}),
            'monthly_salary': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'join_date': forms.DateInput(attrs={'class': BASE_INPUT, 'type': 'date'}),
            'photo': forms.FileInput(attrs={'class': BASE_FILE, 'accept': 'image/*'}),
            'status': forms.Select(attrs={'class': BASE_SELECT}),
        }


class MonthlyFeeAdjustForm(forms.ModelForm):
    class Meta:
        model = MonthlyFee
        fields = ['total_fee', 'late_fee', 'discount', 'due_date', 'notes']
        widgets = {
            'total_fee': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'late_fee': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'discount': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'due_date': forms.DateInput(attrs={'class': BASE_INPUT, 'type': 'date'}),
            'notes': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Reason for discount, late fee, or note'}),
        }


class FeePaymentForm(forms.ModelForm):
    class Meta:
        model = FeePayment
        fields = ['amount', 'payment_mode', 'paid_on', 'remarks']
        widgets = {
            'amount': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '1'}),
            'payment_mode': forms.Select(attrs={'class': BASE_SELECT}),
            'paid_on': forms.DateInput(attrs={'class': BASE_INPUT, 'type': 'date'}),
            'remarks': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'UPI Ref / Transaction ID or note'}),
        }


class SalaryAdvanceForm(forms.ModelForm):
    class Meta:
        model = SalaryAdvance
        fields = ['staff', 'month', 'amount', 'advance_date', 'payment_mode', 'remarks']
        widgets = {
            'staff': forms.Select(attrs={'class': BASE_SELECT}),
            'month': forms.TextInput(attrs={'class': BASE_INPUT, 'type': 'month'}),
            'amount': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '1'}),
            'advance_date': forms.DateInput(attrs={'class': BASE_INPUT, 'type': 'date'}),
            'payment_mode': forms.Select(attrs={'class': BASE_SELECT}),
            'remarks': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Reason / voucher note'}),
        }


class SalaryPaymentForm(forms.ModelForm):
    class Meta:
        model = SalaryPayment
        fields = [
            'base_salary',
            'present_days',
            'half_days',
            'absent_days',
            'deduction',
            'advance_deducted',
            'bonus',
            'net_paid',
            'payment_mode',
            'paid_on',
            'remarks',
        ]
        widgets = {
            'base_salary': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'present_days': forms.NumberInput(attrs={'class': BASE_INPUT, 'min': '0'}),
            'half_days': forms.NumberInput(attrs={'class': BASE_INPUT, 'min': '0'}),
            'absent_days': forms.NumberInput(attrs={'class': BASE_INPUT, 'min': '0'}),
            'deduction': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'advance_deducted': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'bonus': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'net_paid': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '0'}),
            'payment_mode': forms.Select(attrs={'class': BASE_SELECT}),
            'paid_on': forms.DateInput(attrs={'class': BASE_INPUT, 'type': 'date'}),
            'remarks': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Payment reference / note'}),
        }


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ['title', 'category', 'amount', 'expense_date', 'payment_mode', 'paid_to', 'notes']
        widgets = {
            'title': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'e.g. Monthly Building Rent, Bescom Bill'}),
            'category': forms.Select(attrs={'class': BASE_SELECT}),
            'amount': forms.NumberInput(attrs={'class': BASE_INPUT, 'step': '0.01', 'min': '1'}),
            'expense_date': forms.DateInput(attrs={'class': BASE_INPUT, 'type': 'date'}),
            'payment_mode': forms.Select(attrs={'class': BASE_SELECT}),
            'paid_to': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Landlord / Utility / Vendor name'}),
            'notes': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Bill number or remarks'}),
        }
