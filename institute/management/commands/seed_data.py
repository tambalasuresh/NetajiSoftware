from datetime import date, time, timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from institute.models import (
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
    default_due_date_for_month,
)


def shift_month(base_date: date, offset: int) -> str:
    year = base_date.year
    month = base_date.month + offset
    while month <= 0:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return f'{year:04d}-{month:02d}'


class Command(BaseCommand):
    help = 'Populate sample institute courses, batches, students, staff, attendance, fees, payroll, and expenses.'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true', help='Clear existing institute data before seeding.')

    def handle(self, *args, **options):
        if options['force']:
            Expense.objects.all().delete()
            SalaryPayment.objects.all().delete()
            SalaryAdvance.objects.all().delete()
            FeePayment.objects.all().delete()
            MonthlyFee.objects.all().delete()
            StudentAttendance.objects.all().delete()
            StaffAttendance.objects.all().delete()
            Student.objects.all().delete()
            Batch.objects.all().delete()
            Staff.objects.all().delete()
            Course.objects.all().delete()

        if Course.objects.exists() or Student.objects.exists():
            self.stdout.write(self.style.WARNING('Database already has institute data. Use --force to re-seed.'))
            return

        today = timezone.localdate()
        current_month = today.strftime('%Y-%m')
        prev_month = shift_month(today, -1)

        staff_seed = [
            ('Suresh Kumar', 'Senior Trainer', 'IT & Web Development', 'HTML, CSS, JavaScript, React', '+91 98100 10001', Decimal('38000.00'), today - timedelta(days=420)),
            ('Neha Kulkarni', 'Faculty', 'Python & Data Science', 'Python, Django, SQL', '+91 98100 10002', Decimal('32000.00'), today - timedelta(days=310)),
            ('Ramesh Tiwari', 'Faculty', 'Accounts & Tally', 'Tally Prime, GST, Accounting', '+91 98100 10003', Decimal('28000.00'), today - timedelta(days=260)),
            ('Pooja Singh', 'Coordinator', 'Admissions & Counselling', 'Student Counselling, MS Office', '+91 98100 10004', Decimal('22000.00'), today - timedelta(days=190)),
            ('Amit Joshi', 'Accountant', 'Finance & Fee Desk', 'Billing, Payroll, Tally', '+91 98100 10005', Decimal('24000.00'), today - timedelta(days=150)),
        ]

        staff_list = []
        for name, role, dept, subjects, phone, salary, jdate in staff_seed:
            staff_list.append(
                Staff.objects.create(
                    full_name=name,
                    role=role,
                    department=dept,
                    assigned_subjects=subjects,
                    phone=phone,
                    email=f"{name.lower().replace(' ', '.')}@netajiinstitute.edu",
                    monthly_salary=salary,
                    join_date=jdate,
                    status=Staff.STATUS_ACTIVE,
                )
            )

        courses = [
            Course.objects.create(
                name='Full Stack Web Development',
                code='FSWD',
                default_monthly_fee=Decimal('3500.00'),
                registration_fee=Decimal('1000.00'),
                duration_months=6,
                schedule='Mon-Sat • 09:00 AM - 11:00 AM',
            ),
            Course.objects.create(
                name='Python & Django Backend',
                code='PYDJ',
                default_monthly_fee=Decimal('3000.00'),
                registration_fee=Decimal('800.00'),
                duration_months=4,
                schedule='Mon-Sat • 11:30 AM - 01:30 PM',
            ),
            Course.objects.create(
                name='Tally Prime & GST Accounting',
                code='TALLY',
                default_monthly_fee=Decimal('2200.00'),
                registration_fee=Decimal('500.00'),
                duration_months=3,
                schedule='Mon-Fri • 03:00 PM - 04:30 PM',
            ),
            Course.objects.create(
                name='DCA & MS Office Mastery',
                code='DCA',
                default_monthly_fee=Decimal('1800.00'),
                registration_fee=Decimal('500.00'),
                duration_months=6,
                schedule='Mon-Sat • 05:00 PM - 06:30 PM',
            ),
        ]

        batches = [
            Batch.objects.create(course=courses[0], name='Morning Batch A', timing='Mon-Sat • 09:00 AM - 11:00 AM', instructor=staff_list[0]),
            Batch.objects.create(course=courses[1], name='Midday Batch B', timing='Mon-Sat • 11:30 AM - 01:30 PM', instructor=staff_list[1]),
            Batch.objects.create(course=courses[2], name='Afternoon Batch C', timing='Mon-Fri • 03:00 PM - 04:30 PM', instructor=staff_list[2]),
            Batch.objects.create(course=courses[3], name='Evening Batch D', timing='Mon-Sat • 05:00 PM - 06:30 PM', instructor=staff_list[3]),
        ]

        students_seed = [
            ('Aarav Sharma', '+91 98201 11223', 'Rajesh Sharma', '+91 98201 11220', courses[0], batches[0], Decimal('1000.00'), Decimal('3500.00'), today - timedelta(days=95), 'Sector 14, Noida', Student.STATUS_ACTIVE),
            ('Priya Verma', '+91 98112 33445', 'Anil Verma', '+91 98112 33440', courses[0], batches[0], Decimal('1000.00'), Decimal('3500.00'), today - timedelta(days=82), 'Indirapuram, Ghaziabad', Student.STATUS_ACTIVE),
            ('Rohan Deshmukh', '+91 97654 22110', 'Sanjay Deshmukh', '+91 97654 22100', courses[1], batches[1], Decimal('800.00'), Decimal('3000.00'), today - timedelta(days=68), 'Vaishali Nagar', Student.STATUS_ACTIVE),
            ('Sneha Patel', '+91 98980 45123', 'Mahesh Patel', '+91 98980 45100', courses[1], batches[1], Decimal('800.00'), Decimal('3000.00'), today - timedelta(days=54), 'MG Road, Block B', Student.STATUS_ACTIVE),
            ('Karan Malhotra', '+91 99104 66778', 'Vikas Malhotra', '+91 99104 66700', courses[2], batches[2], Decimal('500.00'), Decimal('2200.00'), today - timedelta(days=45), 'Laxmi Nagar', Student.STATUS_ACTIVE),
            ('Ananya Iyer', '+91 98450 88991', 'Subramanian Iyer', '+91 98450 88900', courses[2], batches[2], Decimal('500.00'), Decimal('2200.00'), today - timedelta(days=34), 'Shastri Park', Student.STATUS_ACTIVE),
            ('Devansh Gupta', '+91 97111 55442', 'Pradeep Gupta', '+91 97111 55400', courses[3], batches[3], Decimal('500.00'), Decimal('1800.00'), today - timedelta(days=12), 'Civil Lines', Student.STATUS_ACTIVE),
            ('Meera Nair', '+91 96501 77883', 'Gopal Nair', '+91 96501 77800', courses[3], batches[3], Decimal('500.00'), Decimal('1800.00'), today - timedelta(days=4), 'Mayur Vihar Phase 1', Student.STATUS_PENDING),
        ]

        students = []
        for name, phone, pname, pphone, course, batch, adm_fee, fee, adm_date, addr, status in students_seed:
            students.append(
                Student.objects.create(
                    full_name=name,
                    phone=phone,
                    parent_name=pname,
                    parent_phone=pphone,
                    email=f"{name.lower().replace(' ', '.')}@student.edu",
                    course=course,
                    batch=batch,
                    batch_timing=batch.timing,
                    admission_fee=adm_fee,
                    monthly_fee=fee,
                    admission_date=adm_date,
                    address=addr,
                    status=status,
                )
            )

        active_students = [s for s in students if s.status == Student.STATUS_ACTIVE]
        student_statuses = [
            StudentAttendance.STATUS_PRESENT,
            StudentAttendance.STATUS_PRESENT,
            StudentAttendance.STATUS_PRESENT,
            StudentAttendance.STATUS_LATE,
            StudentAttendance.STATUS_PRESENT,
            StudentAttendance.STATUS_ABSENT,
            StudentAttendance.STATUS_PRESENT,
        ]
        for day_offset in range(5):
            att_date = today - timedelta(days=day_offset)
            for idx, st in enumerate(active_students):
                st_status = student_statuses[(idx + day_offset) % len(student_statuses)]
                StudentAttendance.objects.create(
                    student=st,
                    date=att_date,
                    status=st_status,
                    remarks='Traffic delay' if st_status == StudentAttendance.STATUS_LATE else '',
                )
            for s_idx, member in enumerate(staff_list):
                s_status = StaffAttendance.STATUS_HALF_DAY if (day_offset == 1 and s_idx == 3) else StaffAttendance.STATUS_PRESENT
                StaffAttendance.objects.create(
                    staff=member,
                    date=att_date,
                    status=s_status,
                    check_in=time(8, 55),
                    check_out=time(17, 30) if s_status == StaffAttendance.STATUS_PRESENT else time(13, 30),
                )

        # Previous month fees (cleared)
        for st in active_students:
            prev_fee = MonthlyFee.objects.create(
                student=st,
                month=prev_month,
                fee_type=MonthlyFee.TYPE_MONTHLY,
                total_fee=st.monthly_fee,
                due_date=default_due_date_for_month(prev_month),
            )
            FeePayment.objects.create(
                monthly_fee=prev_fee,
                amount=st.monthly_fee,
                payment_mode='UPI',
                paid_on=default_due_date_for_month(prev_month) - timedelta(days=2),
                remarks='Cleared on time',
            )

        # Current month fees (mixed paid, partial, pending, late fee, discount, admission fee)
        for idx, st in enumerate(active_students):
            discount = Decimal('300.00') if idx == 1 else Decimal('0.00')
            late_fee = Decimal('100.00') if idx == 5 else Decimal('0.00')
            curr_fee = MonthlyFee.objects.create(
                student=st,
                month=current_month,
                fee_type=MonthlyFee.TYPE_MONTHLY,
                total_fee=st.monthly_fee,
                discount=discount,
                late_fee=late_fee,
                due_date=default_due_date_for_month(current_month),
                notes='Sibling discount' if discount > 0 else ('Late fee applied' if late_fee > 0 else ''),
            )
            if idx in (0, 1, 2, 4):
                FeePayment.objects.create(
                    monthly_fee=curr_fee,
                    amount=curr_fee.net_payable,
                    payment_mode='UPI' if idx % 2 == 0 else 'Cash',
                    paid_on=today - timedelta(days=idx),
                    remarks='Monthly tuition fee',
                )
            elif idx in (3, 6):
                part = (curr_fee.net_payable / Decimal('2')).quantize(Decimal('1'))
                FeePayment.objects.create(
                    monthly_fee=curr_fee,
                    amount=part,
                    payment_mode='Cash',
                    paid_on=today,
                    remarks='First installment',
                )

        # Admission fee for newest student
        adm_fee_rec = MonthlyFee.objects.create(
            student=students[-2],
            month=current_month,
            fee_type=MonthlyFee.TYPE_ADMISSION,
            total_fee=students[-2].admission_fee,
            due_date=students[-2].admission_date,
            notes='Registration Fee',
        )
        FeePayment.objects.create(
            monthly_fee=adm_fee_rec,
            amount=adm_fee_rec.net_payable,
            payment_mode='UPI',
            paid_on=students[-2].admission_date,
            remarks='Admission registration fee',
        )

        # Staff Advances & Previous Month Salary Payments
        SalaryAdvance.objects.create(
            staff=staff_list[3],
            month=current_month,
            amount=Decimal('3000.00'),
            advance_date=today - timedelta(days=3),
            payment_mode='Cash',
            remarks='Personal advance',
        )

        for member in staff_list:
            SalaryPayment.objects.create(
                staff=member,
                month=prev_month,
                base_salary=member.monthly_salary,
                present_days=26,
                half_days=0,
                absent_days=0,
                deduction=Decimal('0.00'),
                advance_deducted=Decimal('0.00'),
                bonus=Decimal('0.00'),
                net_paid=member.monthly_salary,
                payment_mode='Bank Transfer',
                paid_on=today.replace(day=2) if today.day >= 2 else today,
                remarks='Previous month salary settled',
            )

        # Operational Expenses
        expenses_seed = [
            ('Institute Classroom Rent', 'Rent', Decimal('18000.00'), today.replace(day=5) if today.day >= 5 else today, 'Bank Transfer', 'Sharma Properties', 'Monthly rent'),
            ('Electricity Bill', 'Electricity', Decimal('3450.00'), today - timedelta(days=4), 'UPI', 'BESCOM / Power Utility', 'Meter #4421'),
            ('Fiber Broadband Internet', 'Internet', Decimal('1499.00'), today - timedelta(days=2), 'UPI', 'Airtel Xstream', '1 Gbps plan'),
            ('Printed Notes & Markers', 'Stationery', Decimal('850.00'), today, 'Cash', 'Gupta Stationers', 'Whiteboard markers & handouts'),
        ]
        for title, cat, amt, edate, mode, vendor, note in expenses_seed:
            Expense.objects.create(
                title=title,
                category=cat,
                amount=amt,
                expense_date=edate,
                payment_mode=mode,
                paid_to=vendor,
                notes=note,
            )

        self.stdout.write(self.style.SUCCESS('Seeded complete Netaji Institute A-F dataset successfully.'))
