from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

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


class InstituteFullSuiteTests(TestCase):
    def setUp(self):
        self.staff = Staff.objects.create(
            full_name='Test Faculty',
            role='Faculty',
            assigned_subjects='Python, Django',
            phone='9123456780',
            monthly_salary=Decimal('30000.00'),
        )
        self.course = Course.objects.create(
            name='Python & Django',
            code='PYDJ',
            default_monthly_fee=Decimal('3000.00'),
            registration_fee=Decimal('500.00'),
            schedule='Mon-Sat • 10:00 AM',
        )
        self.batch = Batch.objects.create(
            course=self.course,
            name='Morning Batch A',
            timing='Mon-Sat • 10:00 AM',
            instructor=self.staff,
        )
        self.student = Student.objects.create(
            full_name='Test Student',
            phone='9876543210',
            parent_name='Parent Name',
            parent_phone='9876543211',
            course=self.course,
            batch=self.batch,
            admission_fee=Decimal('500.00'),
            monthly_fee=Decimal('3000.00'),
        )

    def test_all_pages_render_200(self):
        urls = [
            reverse('dashboard'),
            reverse('student_list'),
            reverse('student_create'),
            reverse('student_detail', args=[self.student.pk]),
            reverse('course_list'),
            reverse('course_create'),
            reverse('batch_create'),
            reverse('staff_list'),
            reverse('staff_create'),
            reverse('staff_payroll'),
            reverse('student_attendance'),
            reverse('staff_attendance'),
            reverse('fee_list'),
            reverse('finance_dashboard'),
            reverse('expense_create'),
            reverse('reports_center'),
        ]
        for url in urls:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f'Failed on {url}')

    def test_admission_creates_reg_and_monthly_fees(self):
        res = self.client.post(
            reverse('student_create'),
            {
                'full_name': 'Aditi Rao',
                'phone': '9988776655',
                'parent_name': 'Suresh Rao',
                'parent_phone': '9988776600',
                'course': self.course.pk,
                'batch': self.batch.pk,
                'admission_fee': '500.00',
                'monthly_fee': '3000.00',
                'admission_date': timezone.localdate().strftime('%Y-%m-%d'),
                'status': 'active',
                'create_admission_fee': 'on',
                'generate_fee': 'on',
            },
        )
        self.assertEqual(res.status_code, 302)
        aditi = Student.objects.get(full_name='Aditi Rao')
        month_str = timezone.localdate().strftime('%Y-%m')
        self.assertTrue(MonthlyFee.objects.filter(student=aditi, month=month_str, fee_type='admission').exists())
        self.assertTrue(MonthlyFee.objects.filter(student=aditi, month=month_str, fee_type='monthly').exists())

    def test_attendance_and_absence_notification(self):
        today_str = timezone.localdate().strftime('%Y-%m-%d')
        self.client.post(
            reverse('student_attendance'),
            {
                'date': today_str,
                f'status_{self.student.id}': 'absent',
                f'remarks_{self.student.id}': 'Sick leave',
            },
        )
        att = StudentAttendance.objects.get(student=self.student, date=timezone.localdate())
        self.assertEqual(att.status, 'absent')
        self.client.post(reverse('notify_parent_absence', args=[att.pk]))
        att.refresh_from_db()
        self.assertTrue(att.parent_notified)

    def test_fees_late_fee_reminder_and_payments(self):
        month_str = '2026-11'
        self.client.post(reverse('fee_generate'), {'month': month_str})
        mf = MonthlyFee.objects.get(student=self.student, month=month_str, fee_type='monthly')
        self.client.post(
            reverse('fee_adjust', args=[mf.pk]),
            {
                'total_fee': '3000.00',
                'late_fee': '200.00',
                'discount': '100.00',
                'due_date': '2026-11-10',
                'notes': 'Late fee added',
            },
        )
        mf.refresh_from_db()
        self.assertEqual(mf.net_payable, Decimal('3100.00'))

        self.client.post(reverse('fee_remind', args=[mf.pk]))
        mf.refresh_from_db()
        self.assertEqual(mf.reminder_count, 1)

        self.client.post(
            reverse('fee_pay', args=[mf.pk]),
            {'amount': '3100.00', 'payment_mode': 'UPI', 'paid_on': '2026-11-11'},
        )
        mf.refresh_from_db()
        self.assertEqual(mf.status, MonthlyFee.STATUS_PAID)
        self.assertEqual(FeePayment.objects.filter(monthly_fee=mf).count(), 1)

    def test_staff_advance_salary_payment_and_expense(self):
        month_str = '2026-11'
        SalaryAdvance.objects.create(
            staff=self.staff,
            month=month_str,
            amount=Decimal('2000.00'),
        )
        res = self.client.post(
            reverse('staff_pay_salary', args=[self.staff.pk]) + f'?month={month_str}',
            {
                'month': month_str,
                'base_salary': '30000.00',
                'present_days': '28',
                'half_days': '0',
                'absent_days': '2',
                'deduction': '2000.00',
                'advance_deducted': '2000.00',
                'bonus': '0.00',
                'net_paid': '26000.00',
                'payment_mode': 'Bank Transfer',
                'paid_on': '2026-11-28',
            },
        )
        self.assertEqual(res.status_code, 302)
        sp = SalaryPayment.objects.get(staff=self.staff, month=month_str)
        self.assertTrue(sp.slip_no.startswith('SAL-202611-'))
        self.assertEqual(self.client.get(reverse('salary_slip', args=[sp.pk])).status_code, 200)

        res_exp = self.client.post(
            reverse('expense_create'),
            {
                'title': 'Electricity Bill',
                'category': 'Electricity',
                'amount': '2500.00',
                'expense_date': '2026-11-28',
                'payment_mode': 'UPI',
            },
        )
        self.assertEqual(res_exp.status_code, 302)
        self.assertTrue(Expense.objects.filter(title='Electricity Bill').exists())
