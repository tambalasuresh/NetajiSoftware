from datetime import timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from billing.models import InstituteSubscription, SubscriptionInvoice, SubscriptionPlan
from billing.services import create_custom_need_from_template, ensure_catalog_seeded, sync_institute_modules
from core.models import Institute, InstituteMembership, User
from workspace.models import (
    Batch,
    Course,
    CustomNeedEntry,
    Exam,
    ExamQuestion,
    ExamResult,
    ExamSubjectPaper,
    Expense,
    ModuleSubField,
    SalaryPayout,
    StaffMember,
    Student,
    StudentAttendance,
    StudentFee,
    Subject,
)


class Command(BaseCommand):
    help = 'Seed SaaS plans, modules, platform admin, and two isolated demo institutes.'

    @transaction.atomic
    def handle(self, *args, **options):
        ensure_catalog_seeded()
        starter = SubscriptionPlan.objects.get(slug='starter')
        growth = SubscriptionPlan.objects.get(slug='growth')

        # 1. Platform Admin
        admin_user, created = User.objects.get_or_create(
            email='superadmin@edupulse.in',
            defaults={
                'username': 'superadmin',
                'first_name': 'Platform',
                'last_name': 'Operator',
                'is_platform_admin': True,
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created:
            admin_user.set_password('admin1234')
            admin_user.save()

        # 2. Demo Institute 1: Alpha Career Academy (Active Growth Plan)
        u1, c1 = User.objects.get_or_create(
            email='alpha@edupulse.in',
            defaults={
                'username': 'alpha_owner',
                'first_name': 'Raghav',
                'last_name': 'Sharma',
                'phone': '+91 98200 11223',
            },
        )
        if c1:
            u1.set_password('demo1234')
            u1.save()

        inst1, inst1_created = Institute.objects.get_or_create(
            email='alpha@edupulse.in',
            defaults={
                'name': 'Alpha Career Academy',
                'institute_type': 'coaching',
                'owner': u1,
                'phone': '+91 98200 11223',
                'city': 'Pune',
                'onboarding_completed': True,
            },
        )
        InstituteMembership.objects.get_or_create(institute=inst1, user=u1, defaults={'role': 'owner'})
        sub1, _ = InstituteSubscription.objects.get_or_create(
            institute=inst1,
            defaults={
                'plan': growth,
                'status': 'active',
                'current_period_start': timezone.now(),
                'current_period_end': timezone.now() + timedelta(days=28),
            },
        )
        sync_institute_modules(
            inst1,
            ['courses', 'students', 'fees', 'attendance', 'staff', 'finance', 'reports', 'exams', 'custom_needs'],
        )

        if inst1_created:
            today = timezone.localdate()
            m_start = today.replace(day=1)
            SubscriptionInvoice.objects.create(
                institute=inst1,
                plan=growth,
                plan_amount=growth.monthly_price,
                addons_amount=Decimal('299.00'),
                gst_amount=Decimal('503.64'),
                total_amount=Decimal('3301.64'),
                addon_modules_snapshot=[{'key': 'finance', 'name': 'Expenses & Cashflow', 'price': '299.00'}],
                payment_method='upi',
                payment_status='paid',
                transaction_ref='UPI2026ALPHA01',
                billing_period_start=today,
                billing_period_end=today + timedelta(days=30),
                paid_at=timezone.now(),
            )
            c_jee = Course.objects.create(
                institute=inst1, name='JEE Main & Advanced', code='JEE-27',
                duration_months=12, monthly_fee=Decimal('4500.00'), admission_fee=Decimal('2000.00'),
            )
            b_morn = Batch.objects.create(
                institute=inst1, course=c_jee, name='Morning Zenith', schedule='Mon-Sat 7:30 AM - 10:30 AM', capacity=45
            )
            s1 = Student.objects.create(
                institute=inst1, full_name='Aarav Kulkarni', phone='9811100001',
                parent_name='Sunil Kulkarni', parent_phone='9811100002', course=c_jee, batch=b_morn,
            )
            s2 = Student.objects.create(
                institute=inst1, full_name='Meera Joshi', phone='9811100003',
                parent_name='Kavita Joshi', parent_phone='9811100004', course=c_jee, batch=b_morn,
            )
            StudentFee.objects.create(
                institute=inst1, student=s1, billing_month=m_start, fee_type='monthly',
                amount_due=Decimal('4500.00'), amount_paid=Decimal('4500.00'), payment_method='upi',
            )
            StudentFee.objects.create(
                institute=inst1, student=s2, billing_month=m_start, fee_type='monthly',
                amount_due=Decimal('4500.00'), amount_paid=Decimal('2000.00'), payment_method='cash',
            )
            StudentAttendance.objects.create(institute=inst1, student=s1, date=today, status='present')
            StudentAttendance.objects.create(institute=inst1, student=s2, date=today, status='present')
            StaffMember.objects.create(
                institute=inst1, full_name='Prof. Vikram Nair', role_title='Physics HOD',
                phone='9822200001', monthly_salary=Decimal('42000.00'),
            )
            Expense.objects.create(
                institute=inst1, title='Campus Monthly Rent', category='rent',
                amount=Decimal('28000.00'), expense_date=today,
            )
            cn1 = create_custom_need_from_template(inst1, 'enquiries')
            CustomNeedEntry.objects.create(
                institute=inst1, need=cn1, title='Rohan Deshmukh',
                data={'phone': '9890011122', 'interested_course': 'JEE-27', 'follow_up_date': str(today), 'source': 'Walk-in'},
                status='in_progress',
            )
            create_custom_need_from_template(inst1, 'exams')

        # Ensure sample core sub-fields exist for Alpha Career Academy
        ModuleSubField.objects.get_or_create(
            institute=inst1, target_module='students', key='blood_group',
            defaults={'label': 'Blood Group', 'field_type': 'select', 'options_csv': 'A+, B+, O+, AB+, O-', 'display_order': 1},
        )
        ModuleSubField.objects.get_or_create(
            institute=inst1, target_module='students', key='scholarship_pct',
            defaults={'label': 'Scholarship %', 'field_type': 'number', 'display_order': 2},
        )
        ModuleSubField.objects.get_or_create(
            institute=inst1, target_module='courses', key='delivery_mode',
            defaults={'label': 'Delivery Mode', 'field_type': 'select', 'options_csv': 'Offline Classroom, Online Live, Hybrid', 'display_order': 1},
        )

        # Ensure sample Subjects & Exam with subject-wise scores for Alpha Career Academy
        if not Exam.objects.filter(institute=inst1).exists():
            c_jee = Course.objects.filter(institute=inst1).first()
            b_morn = Batch.objects.filter(institute=inst1).first()
            subj_phy, _ = Subject.objects.get_or_create(institute=inst1, course=c_jee, name='Physics')
            subj_chem, _ = Subject.objects.get_or_create(institute=inst1, course=c_jee, name='Chemistry')
            subj_math, _ = Subject.objects.get_or_create(institute=inst1, course=c_jee, name='Mathematics')
            exam1 = Exam.objects.create(
                institute=inst1,
                title='Monthly Assessment - Unit 1',
                course=c_jee,
                batch=b_morn,
                exam_date=timezone.localdate(),
                status='published',
            )
            p_phy = ExamSubjectPaper.objects.create(institute=inst1, exam=exam1, subject=subj_phy, paper_date=timezone.localdate(), max_marks=Decimal('100'), passing_marks=Decimal('35'))
            p_chem = ExamSubjectPaper.objects.create(institute=inst1, exam=exam1, subject=subj_chem, paper_date=timezone.localdate(), max_marks=Decimal('100'), passing_marks=Decimal('35'))
            p_math = ExamSubjectPaper.objects.create(institute=inst1, exam=exam1, subject=subj_math, paper_date=timezone.localdate(), max_marks=Decimal('100'), passing_marks=Decimal('35'))

            students_list = list(Student.objects.filter(institute=inst1, status='active')[:2])
            if len(students_list) >= 1:
                ExamResult.objects.create(institute=inst1, exam=exam1, paper=p_phy, student=students_list[0], marks_obtained=Decimal('88'))
                ExamResult.objects.create(institute=inst1, exam=exam1, paper=p_chem, student=students_list[0], marks_obtained=Decimal('82'))
                ExamResult.objects.create(institute=inst1, exam=exam1, paper=p_math, student=students_list[0], marks_obtained=Decimal('94'))
            if len(students_list) >= 2:
                ExamResult.objects.create(institute=inst1, exam=exam1, paper=p_phy, student=students_list[1], marks_obtained=Decimal('76'))
                ExamResult.objects.create(institute=inst1, exam=exam1, paper=p_chem, student=students_list[1], marks_obtained=Decimal('91'))
                ExamResult.objects.create(institute=inst1, exam=exam1, paper=p_math, student=students_list[1], marks_obtained=Decimal('84'))

        # Ensure sample questions exist on the first Physics paper
        first_paper = ExamSubjectPaper.objects.filter(institute=inst1).first()
        if first_paper and not first_paper.questions.exists():
            ExamQuestion.objects.create(
                institute=inst1, paper=first_paper, question_number=1, section_title='Section A - MCQs',
                question_type='mcq', question_text='What is the SI unit of electric charge?',
                option_a='Ampere', option_b='Coulomb', option_c='Volt', option_d='Ohm',
                correct_answer='B) Coulomb', marks=Decimal('2'),
            )
            ExamQuestion.objects.create(
                institute=inst1, paper=first_paper, question_number=2, section_title='Section B - Short Answer',
                question_type='short', question_text='State Newton’s Second Law of Motion with its formula.',
                correct_answer='F = ma', marks=Decimal('5'),
            )

        # 3. Demo Institute 2: Bright Future Tuition (Starter Trial)
        u2, c2 = User.objects.get_or_create(
            email='bright@edupulse.in',
            defaults={
                'username': 'bright_owner',
                'first_name': 'Sneha',
                'last_name': 'Patel',
                'phone': '+91 97123 44556',
            },
        )
        if c2:
            u2.set_password('demo1234')
            u2.save()

        inst2, inst2_created = Institute.objects.get_or_create(
            email='bright@edupulse.in',
            defaults={
                'name': 'Bright Future Tuition',
                'institute_type': 'tuition',
                'owner': u2,
                'phone': '+91 97123 44556',
                'city': 'Ahmedabad',
                'onboarding_completed': True,
            },
        )
        InstituteMembership.objects.get_or_create(institute=inst2, user=u2, defaults={'role': 'owner'})
        InstituteSubscription.objects.get_or_create(
            institute=inst2,
            defaults={
                'plan': starter,
                'status': 'trial',
                'trial_ends_at': timezone.now() + timedelta(days=12),
            },
        )
        sync_institute_modules(inst2, ['courses', 'students', 'fees', 'custom_needs'])

        if inst2_created:
            c_math = Course.objects.create(
                institute=inst2, name='Class 10 Board Maths', code='MTH-10',
                duration_months=10, monthly_fee=Decimal('1800.00'),
            )
            b_eve = Batch.objects.create(
                institute=inst2, course=c_math, name='Evening Batch A', schedule='Mon-Fri 5:00 PM - 6:30 PM', capacity=25
            )
            Student.objects.create(
                institute=inst2, full_name='Diya Shah', phone='9700011122', course=c_math, batch=b_eve
            )
            cn_lib = create_custom_need_from_template(inst2, 'library')
            CustomNeedEntry.objects.create(
                institute=inst2, need=cn_lib, title='RD Sharma Class 10 Maths',
                data={'isbn_or_code': 'BK-104', 'author': 'R.D. Sharma', 'issued_to': 'Diya Shah', 'due_date': str(timezone.localdate() + timedelta(days=7))},
                status='active',
            )

        self.stdout.write(self.style.SUCCESS('Seeded EduPulse SaaS plans, platform admin, and 2 isolated demo institutes.'))
