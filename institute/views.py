import csv
from datetime import date, datetime, time
from decimal import Decimal
from urllib.parse import quote
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    BatchForm,
    CourseForm,
    ExpenseForm,
    FeePaymentForm,
    MonthlyFeeAdjustForm,
    SalaryAdvanceForm,
    SalaryPaymentForm,
    StaffForm,
    StudentForm,
)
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
    default_due_date_for_month,
)


def _parse_month(month_str: str | None) -> str:
    if month_str:
        try:
            datetime.strptime(month_str, '%Y-%m')
            return month_str
        except ValueError:
            pass
    return timezone.localdate().strftime('%Y-%m')


def _parse_date(date_str: str | None) -> date:
    if date_str:
        try:
            return datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    return timezone.localdate()


def _parse_time(val: str) -> time | None:
    if not val:
        return None
    for fmt in ('%H:%M', '%H:%M:%S'):
        try:
            return datetime.strptime(val, fmt).time()
        except ValueError:
            continue
    return None


def _month_display(month_str: str) -> str:
    try:
        return datetime.strptime(month_str, '%Y-%m').strftime('%B %Y')
    except ValueError:
        return month_str


def _ensure_monthly_fees(month_str: str) -> int:
    active_students = Student.objects.filter(status=Student.STATUS_ACTIVE).select_related('course')
    existing_ids = set(
        MonthlyFee.objects.filter(month=month_str, fee_type=MonthlyFee.TYPE_MONTHLY).values_list('student_id', flat=True)
    )
    due_date = default_due_date_for_month(month_str)
    to_create = []
    for student in active_students:
        if student.id not in existing_ids:
            to_create.append(
                MonthlyFee(
                    student=student,
                    month=month_str,
                    fee_type=MonthlyFee.TYPE_MONTHLY,
                    total_fee=student.monthly_fee,
                    discount=Decimal('0.00'),
                    late_fee=Decimal('0.00'),
                    paid_amount=Decimal('0.00'),
                    due_date=due_date,
                    status=MonthlyFee.STATUS_PENDING,
                )
            )
    if to_create:
        MonthlyFee.objects.bulk_create(to_create)
    return len(to_create)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def dashboard(request):
    today = timezone.localdate()
    selected_month = _parse_month(request.GET.get('month'))
    year_num = int(selected_month[:4])
    month_num = int(selected_month[5:7])

    active_students_count = Student.objects.filter(status=Student.STATUS_ACTIVE).count()
    pending_admissions_count = Student.objects.filter(status=Student.STATUS_PENDING).count()
    new_this_month = Student.objects.filter(
        admission_date__year=year_num,
        admission_date__month=month_num,
    ).count()

    active_staff_qs = Staff.objects.filter(status=Staff.STATUS_ACTIVE)
    active_staff_count = active_staff_qs.count()
    monthly_payroll = active_staff_qs.aggregate(total=Sum('monthly_salary'))['total'] or Decimal('0.00')

    # Today's attendance
    stu_att_today = StudentAttendance.objects.filter(date=today, student__status=Student.STATUS_ACTIVE)
    stu_present_today = stu_att_today.filter(
        status__in=[StudentAttendance.STATUS_PRESENT, StudentAttendance.STATUS_LATE]
    ).count()
    stu_att_pct = round((stu_present_today / active_students_count) * 100) if active_students_count else 0

    staff_att_today = StaffAttendance.objects.filter(date=today, staff__status=Staff.STATUS_ACTIVE)
    staff_present_today = staff_att_today.filter(
        status__in=[StaffAttendance.STATUS_PRESENT, StaffAttendance.STATUS_HALF_DAY]
    ).count()

    # Monthly fee summary
    month_fees = MonthlyFee.objects.filter(month=selected_month).select_related('student', 'student__course')
    net_billed = Decimal('0.00')
    total_collected = Decimal('0.00')
    total_due = Decimal('0.00')
    paid_count = partial_count = pending_count = 0

    for mf in month_fees:
        net_billed += mf.net_payable
        total_collected += mf.paid_amount
        total_due += mf.balance_due
        if mf.status == MonthlyFee.STATUS_PAID:
            paid_count += 1
        elif mf.status == MonthlyFee.STATUS_PARTIAL:
            partial_count += 1
        else:
            pending_count += 1

    collection_pct = round((total_collected / net_billed) * 100) if net_billed > 0 else 0

    # Monthly Finance Snapshot
    monthly_expenses = (
        Expense.objects.filter(expense_date__year=year_num, expense_date__month=month_num).aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    monthly_salaries_paid = (
        SalaryPayment.objects.filter(month=selected_month).aggregate(total=Sum('net_paid'))['total']
        or Decimal('0.00')
    )
    monthly_income_received = (
        FeePayment.objects.filter(paid_on__year=year_num, paid_on__month=month_num).aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    monthly_net_profit = monthly_income_received - monthly_expenses - monthly_salaries_paid

    courses = (
        Course.objects.filter(is_active=True)
        .annotate(active_count=Count('students', filter=Q(students__status=Student.STATUS_ACTIVE)))
        .order_by('-active_count', 'name')
    )

    recent_students = Student.objects.select_related('course', 'batch').order_by('-admission_date', '-id')[:5]
    recent_payments = (
        FeePayment.objects.select_related('monthly_fee', 'monthly_fee__student', 'monthly_fee__student__course')
        .order_by('-paid_on', '-id')[:6]
    )
    pending_fees = (
        month_fees.exclude(status=MonthlyFee.STATUS_PAID)
        .order_by('due_date', 'student__full_name')[:6]
    )

    return render(
        request,
        'institute/dashboard.html',
        {
            'nav_active': 'dashboard',
            'today': today,
            'selected_month': selected_month,
            'selected_month_label': _month_display(selected_month),
            'active_students_count': active_students_count,
            'pending_admissions_count': pending_admissions_count,
            'new_this_month': new_this_month,
            'active_staff_count': active_staff_count,
            'monthly_payroll': monthly_payroll,
            'stu_present_today': stu_present_today,
            'stu_att_pct': stu_att_pct,
            'staff_present_today': staff_present_today,
            'net_billed': net_billed,
            'total_collected': total_collected,
            'total_due': total_due,
            'collection_pct': collection_pct,
            'paid_count': paid_count,
            'partial_count': partial_count,
            'pending_count': pending_count,
            'monthly_income_received': monthly_income_received,
            'monthly_expenses': monthly_expenses,
            'monthly_salaries_paid': monthly_salaries_paid,
            'monthly_net_profit': monthly_net_profit,
            'courses': courses,
            'recent_students': recent_students,
            'recent_payments': recent_payments,
            'pending_fees': pending_fees,
        },
    )


# ---------------------------------------------------------------------------
# A. Student Registrations & Admissions
# ---------------------------------------------------------------------------
def student_list(request):
    q = request.GET.get('q', '').strip()
    course_id = request.GET.get('course', '').strip()
    batch_id = request.GET.get('batch', '').strip()
    status = request.GET.get('status', '').strip()

    students = Student.objects.select_related('course', 'batch').all()
    if q:
        students = students.filter(
            Q(reg_no__icontains=q)
            | Q(full_name__icontains=q)
            | Q(phone__icontains=q)
            | Q(parent_name__icontains=q)
        )
    if course_id:
        students = students.filter(course_id=course_id)
    if batch_id:
        students = students.filter(batch_id=batch_id)
    if status:
        students = students.filter(status=status)

    summary = {
        'total': Student.objects.count(),
        'active': Student.objects.filter(status=Student.STATUS_ACTIVE).count(),
        'pending': Student.objects.filter(status=Student.STATUS_PENDING).count(),
        'left': Student.objects.filter(status=Student.STATUS_LEFT).count(),
    }

    return render(
        request,
        'institute/students/list.html',
        {
            'nav_active': 'students',
            'students': students,
            'courses': Course.objects.filter(is_active=True),
            'batches': Batch.objects.filter(is_active=True).select_related('course'),
            'q': q,
            'selected_course': course_id,
            'selected_batch': batch_id,
            'selected_status': status,
            'summary': summary,
        },
    )


def _student_form_meta():
    courses = Course.objects.filter(is_active=True)
    batches = Batch.objects.filter(is_active=True).select_related('course', 'instructor')
    course_defaults = {
        str(c.pk): {
            'fee': str(c.default_monthly_fee),
            'admission_fee': str(c.registration_fee),
            'schedule': c.schedule,
        }
        for c in courses
    }
    batch_defaults = {
        str(b.pk): {
            'course_id': str(b.course_id),
            'name': b.name,
            'timing': b.timing,
        }
        for b in batches
    }
    return course_defaults, batch_defaults


def student_create(request):
    courses = Course.objects.filter(is_active=True)
    if request.method == 'POST':
        form = StudentForm(request.POST, request.FILES)
        if form.is_valid():
            student = form.save()
            adm_month = (student.admission_date or timezone.localdate()).strftime('%Y-%m')
            if request.POST.get('create_admission_fee') == 'on' and student.admission_fee > 0:
                MonthlyFee.objects.get_or_create(
                    student=student,
                    month=adm_month,
                    fee_type=MonthlyFee.TYPE_ADMISSION,
                    defaults={
                        'total_fee': student.admission_fee,
                        'due_date': student.admission_date or timezone.localdate(),
                        'notes': 'Admission / Registration Fee',
                    },
                )
            if request.POST.get('generate_fee') == 'on' and student.status == Student.STATUS_ACTIVE:
                curr_month = timezone.localdate().strftime('%Y-%m')
                MonthlyFee.objects.get_or_create(
                    student=student,
                    month=curr_month,
                    fee_type=MonthlyFee.TYPE_MONTHLY,
                    defaults={
                        'total_fee': student.monthly_fee,
                        'due_date': default_due_date_for_month(curr_month),
                    },
                )
            messages.success(request, f'Student "{student.full_name}" registered ({student.reg_no}).')
            return redirect('student_detail', pk=student.pk)
    else:
        initial = {'admission_date': timezone.localdate()}
        first_course = courses.first()
        if first_course:
            initial['course'] = first_course.pk
            initial['monthly_fee'] = first_course.default_monthly_fee
            initial['admission_fee'] = first_course.registration_fee
            initial['batch_timing'] = first_course.schedule
            first_batch = first_course.batches.filter(is_active=True).first()
            if first_batch:
                initial['batch'] = first_batch.pk
                initial['batch_timing'] = first_batch.timing
        form = StudentForm(initial=initial)

    course_defaults, batch_defaults = _student_form_meta()
    return render(
        request,
        'institute/students/form.html',
        {
            'nav_active': 'students',
            'form': form,
            'is_edit': False,
            'course_defaults': course_defaults,
            'batch_defaults': batch_defaults,
        },
    )


def student_detail(request, pk):
    student = get_object_or_404(Student.objects.select_related('course', 'batch', 'batch__instructor'), pk=pk)
    current_month = timezone.localdate().strftime('%Y-%m')
    month_att = student.attendances.filter(
        date__year=int(current_month[:4]),
        date__month=int(current_month[5:7]),
    )
    att_stats = {
        'present': month_att.filter(status=StudentAttendance.STATUS_PRESENT).count(),
        'late': month_att.filter(status=StudentAttendance.STATUS_LATE).count(),
        'absent': month_att.filter(status=StudentAttendance.STATUS_ABSENT).count(),
        'total': month_att.count(),
    }
    recent_attendance = student.attendances.order_by('-date')[:12]
    monthly_fees = student.monthly_fees.prefetch_related('payments').order_by('-month', 'fee_type')

    return render(
        request,
        'institute/students/detail.html',
        {
            'nav_active': 'students',
            'student': student,
            'att_stats': att_stats,
            'current_month_label': _month_display(current_month),
            'recent_attendance': recent_attendance,
            'monthly_fees': monthly_fees,
        },
    )


def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == 'POST':
        form = StudentForm(request.POST, request.FILES, instance=student)
        if form.is_valid():
            student = form.save()
            messages.success(request, f'Updated profile for "{student.full_name}".')
            return redirect('student_detail', pk=student.pk)
    else:
        form = StudentForm(instance=student)

    course_defaults, batch_defaults = _student_form_meta()
    return render(
        request,
        'institute/students/form.html',
        {
            'nav_active': 'students',
            'form': form,
            'student': student,
            'is_edit': True,
            'course_defaults': course_defaults,
            'batch_defaults': batch_defaults,
        },
    )


@require_POST
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    name = student.full_name
    student.delete()
    messages.success(request, f'Removed student record for "{name}".')
    return redirect('student_list')


# ---------------------------------------------------------------------------
# Courses & Batches
# ---------------------------------------------------------------------------
def course_list(request):
    courses = (
        Course.objects.annotate(
            active_students=Count('students', filter=Q(students__status=Student.STATUS_ACTIVE)),
            total_students=Count('students'),
        )
        .prefetch_related('batches', 'batches__instructor')
        .order_by('-is_active', 'name')
    )
    return render(
        request,
        'institute/courses/list.html',
        {'nav_active': 'courses', 'courses': courses},
    )


def course_create(request):
    if request.method == 'POST':
        form = CourseForm(request.POST)
        if form.is_valid():
            course = form.save()
            messages.success(request, f'Course "{course.name}" created.')
            return redirect('course_list')
    else:
        form = CourseForm()
    return render(
        request,
        'institute/courses/form.html',
        {'nav_active': 'courses', 'form': form, 'is_edit': False},
    )


def course_edit(request, pk):
    course = get_object_or_404(Course, pk=pk)
    if request.method == 'POST':
        form = CourseForm(request.POST, instance=course)
        if form.is_valid():
            course = form.save()
            messages.success(request, f'Course "{course.name}" updated.')
            return redirect('course_list')
    else:
        form = CourseForm(instance=course)
    return render(
        request,
        'institute/courses/form.html',
        {'nav_active': 'courses', 'form': form, 'course': course, 'is_edit': True},
    )


@require_POST
def course_delete(request, pk):
    course = get_object_or_404(Course, pk=pk)
    if course.students.exists():
        messages.error(request, f'Cannot delete "{course.name}" because students are enrolled in it.')
        return redirect('course_list')
    name = course.name
    course.delete()
    messages.success(request, f'Course "{name}" deleted.')
    return redirect('course_list')


def batch_create(request):
    initial = {}
    if request.GET.get('course'):
        initial['course'] = request.GET.get('course')
    if request.method == 'POST':
        form = BatchForm(request.POST)
        if form.is_valid():
            batch = form.save()
            messages.success(request, f'Batch "{batch.name}" created for {batch.course.code}.')
            return redirect('course_list')
    else:
        form = BatchForm(initial=initial)
    return render(
        request,
        'institute/courses/batch_form.html',
        {'nav_active': 'courses', 'form': form, 'is_edit': False},
    )


def batch_edit(request, pk):
    batch = get_object_or_404(Batch, pk=pk)
    if request.method == 'POST':
        form = BatchForm(request.POST, instance=batch)
        if form.is_valid():
            batch = form.save()
            messages.success(request, f'Batch "{batch.name}" updated.')
            return redirect('course_list')
    else:
        form = BatchForm(instance=batch)
    return render(
        request,
        'institute/courses/batch_form.html',
        {'nav_active': 'courses', 'form': form, 'batch': batch, 'is_edit': True},
    )


@require_POST
def batch_delete(request, pk):
    batch = get_object_or_404(Batch, pk=pk)
    name = batch.name
    batch.delete()
    messages.success(request, f'Batch "{name}" deleted.')
    return redirect('course_list')


# ---------------------------------------------------------------------------
# D. Staff Management, Attendance, Advances, Salary & Slips
# ---------------------------------------------------------------------------
def staff_list(request):
    q = request.GET.get('q', '').strip()
    role = request.GET.get('role', '').strip()
    status = request.GET.get('status', '').strip()

    staff_qs = Staff.objects.prefetch_related('assigned_batches', 'assigned_batches__course').all()
    if q:
        staff_qs = staff_qs.filter(
            Q(emp_code__icontains=q)
            | Q(full_name__icontains=q)
            | Q(phone__icontains=q)
            | Q(department__icontains=q)
            | Q(assigned_subjects__icontains=q)
        )
    if role:
        staff_qs = staff_qs.filter(role=role)
    if status:
        staff_qs = staff_qs.filter(status=status)

    active_qs = Staff.objects.filter(status=Staff.STATUS_ACTIVE)
    summary = {
        'total': Staff.objects.count(),
        'active': active_qs.count(),
        'monthly_payroll': active_qs.aggregate(total=Sum('monthly_salary'))['total'] or Decimal('0.00'),
    }

    return render(
        request,
        'institute/staff/list.html',
        {
            'nav_active': 'staff',
            'staff_list': staff_qs,
            'roles': [r[0] for r in Staff.ROLE_CHOICES],
            'q': q,
            'selected_role': role,
            'selected_status': status,
            'summary': summary,
        },
    )


def staff_create(request):
    if request.method == 'POST':
        form = StaffForm(request.POST, request.FILES)
        if form.is_valid():
            member = form.save()
            messages.success(request, f'Staff member "{member.full_name}" added ({member.emp_code}).')
            return redirect('staff_list')
    else:
        form = StaffForm(initial={'join_date': timezone.localdate()})
    return render(
        request,
        'institute/staff/form.html',
        {'nav_active': 'staff', 'form': form, 'is_edit': False},
    )


def staff_edit(request, pk):
    member = get_object_or_404(Staff, pk=pk)
    if request.method == 'POST':
        form = StaffForm(request.POST, request.FILES, instance=member)
        if form.is_valid():
            member = form.save()
            messages.success(request, f'Updated staff details for "{member.full_name}".')
            return redirect('staff_list')
    else:
        form = StaffForm(instance=member)
    return render(
        request,
        'institute/staff/form.html',
        {'nav_active': 'staff', 'form': form, 'member': member, 'is_edit': True},
    )


@require_POST
def staff_delete(request, pk):
    member = get_object_or_404(Staff, pk=pk)
    name = member.full_name
    member.delete()
    messages.success(request, f'Removed staff member "{name}".')
    return redirect('staff_list')


def staff_payroll(request):
    selected_month = _parse_month(request.GET.get('month'))
    year_num = int(selected_month[:4])
    month_num = int(selected_month[5:7])

    if request.method == 'POST':
        adv_form = SalaryAdvanceForm(request.POST)
        if adv_form.is_valid():
            adv = adv_form.save()
            messages.success(request, f'Salary advance of ₹{adv.amount} recorded for {adv.staff.full_name}.')
            return redirect(f'/staff/payroll/?month={adv.month}')
    else:
        adv_form = SalaryAdvanceForm(
            initial={'month': selected_month, 'advance_date': timezone.localdate(), 'payment_mode': 'Cash'}
        )

    staff_members = list(Staff.objects.filter(status=Staff.STATUS_ACTIVE).order_by('full_name'))
    att_records = StaffAttendance.objects.filter(staff__in=staff_members, date__year=year_num, date__month=month_num)
    att_map = {}
    for rec in att_records:
        b = att_map.setdefault(rec.staff_id, {'present': 0, 'half_day': 0, 'absent': 0, 'leave': 0})
        if rec.status in b:
            b[rec.status] += 1

    advances = SalaryAdvance.objects.filter(month=selected_month).select_related('staff')
    adv_totals = {}
    for a in advances:
        adv_totals[a.staff_id] = adv_totals.get(a.staff_id, Decimal('0.00')) + a.amount

    payments = {
        sp.staff_id: sp for sp in SalaryPayment.objects.filter(month=selected_month).select_related('staff')
    }

    rows = []
    total_base = total_adv = total_paid = Decimal('0.00')
    for m in staff_members:
        b = att_map.get(m.id, {'present': 0, 'half_day': 0, 'absent': 0, 'leave': 0})
        adv_amt = adv_totals.get(m.id, Decimal('0.00'))
        daily_rate = (m.monthly_salary / Decimal('30')).quantize(Decimal('0.01')) if m.monthly_salary else Decimal('0.00')
        est_deduction = (daily_rate * (Decimal(b['absent']) + Decimal('0.5') * Decimal(b['half_day']))).quantize(Decimal('1'))
        est_net = max(m.monthly_salary - est_deduction - adv_amt, Decimal('0.00'))
        sp = payments.get(m.id)
        total_base += m.monthly_salary
        total_adv += adv_amt
        if sp:
            total_paid += sp.net_paid
        rows.append({
            'member': m,
            'att': b,
            'advances': adv_amt,
            'est_deduction': est_deduction,
            'est_net': est_net,
            'payment': sp,
        })

    return render(
        request,
        'institute/staff/payroll.html',
        {
            'nav_active': 'staff_payroll',
            'selected_month': selected_month,
            'selected_month_label': _month_display(selected_month),
            'rows': rows,
            'advances': advances,
            'adv_form': adv_form,
            'total_base': total_base,
            'total_adv': total_adv,
            'total_paid': total_paid,
        },
    )


def staff_pay_salary(request, pk):
    member = get_object_or_404(Staff, pk=pk)
    selected_month = _parse_month(request.GET.get('month') or request.POST.get('month'))
    existing = SalaryPayment.objects.filter(staff=member, month=selected_month).first()
    if existing:
        return redirect('salary_slip', pk=existing.pk)

    year_num = int(selected_month[:4])
    month_num = int(selected_month[5:7])
    att_qs = StaffAttendance.objects.filter(staff=member, date__year=year_num, date__month=month_num)
    present_days = att_qs.filter(status=StaffAttendance.STATUS_PRESENT).count()
    half_days = att_qs.filter(status=StaffAttendance.STATUS_HALF_DAY).count()
    absent_days = att_qs.filter(status=StaffAttendance.STATUS_ABSENT).count()

    adv_total = (
        SalaryAdvance.objects.filter(staff=member, month=selected_month).aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    daily_rate = (member.monthly_salary / Decimal('30')).quantize(Decimal('0.01')) if member.monthly_salary else Decimal('0.00')
    suggested_deduction = (daily_rate * (Decimal(absent_days) + Decimal('0.5') * Decimal(half_days))).quantize(Decimal('1'))
    suggested_net = max(member.monthly_salary - suggested_deduction - adv_total, Decimal('0.00'))

    if request.method == 'POST':
        form = SalaryPaymentForm(request.POST)
        if form.is_valid():
            sp = form.save(commit=False)
            sp.staff = member
            sp.month = selected_month
            sp.save()
            messages.success(request, f'Salary paid to {member.full_name} ({sp.slip_no}).')
            return redirect('salary_slip', pk=sp.pk)
    else:
        form = SalaryPaymentForm(
            initial={
                'base_salary': member.monthly_salary,
                'present_days': present_days,
                'half_days': half_days,
                'absent_days': absent_days,
                'deduction': suggested_deduction,
                'advance_deducted': adv_total,
                'bonus': Decimal('0.00'),
                'net_paid': suggested_net,
                'payment_mode': 'Bank Transfer',
                'paid_on': timezone.localdate(),
            }
        )

    return render(
        request,
        'institute/staff/pay_salary.html',
        {
            'nav_active': 'staff_payroll',
            'member': member,
            'selected_month': selected_month,
            'selected_month_label': _month_display(selected_month),
            'form': form,
        },
    )


def salary_slip(request, pk):
    payment = get_object_or_404(SalaryPayment.objects.select_related('staff'), pk=pk)
    return render(
        request,
        'institute/staff/salary_slip.html',
        {
            'nav_active': 'staff_payroll',
            'payment': payment,
            'member': payment.staff,
        },
    )


# ---------------------------------------------------------------------------
# C. Student Attendance & Absence Parent Notifications
# ---------------------------------------------------------------------------
def student_attendance(request):
    selected_date = _parse_date(request.GET.get('date'))
    selected_month = _parse_month(request.GET.get('month') or selected_date.strftime('%Y-%m'))
    course_id = request.GET.get('course', '').strip()
    batch_id = request.GET.get('batch', '').strip()
    tab = request.GET.get('tab', 'daily')
    if tab not in ('daily', 'monthly'):
        tab = 'daily'

    students_qs = Student.objects.filter(status=Student.STATUS_ACTIVE).select_related('course', 'batch').order_by('full_name')
    if course_id:
        students_qs = students_qs.filter(course_id=course_id)
    if batch_id:
        students_qs = students_qs.filter(batch_id=batch_id)
    students = list(students_qs)

    if request.method == 'POST':
        post_date = _parse_date(request.POST.get('date'))
        post_course = request.POST.get('course', '').strip()
        post_batch = request.POST.get('batch', '').strip()
        target_students = Student.objects.filter(status=Student.STATUS_ACTIVE)
        if post_course:
            target_students = target_students.filter(course_id=post_course)
        if post_batch:
            target_students = target_students.filter(batch_id=post_batch)

        valid_statuses = {c[0] for c in StudentAttendance.STATUS_CHOICES}
        with transaction.atomic():
            for st in target_students:
                status_val = request.POST.get(f'status_{st.id}')
                if status_val in valid_statuses:
                    remarks_val = request.POST.get(f'remarks_{st.id}', '').strip()[:200]
                    StudentAttendance.objects.update_or_create(
                        student=st,
                        date=post_date,
                        defaults={'status': status_val, 'remarks': remarks_val},
                    )
        messages.success(request, f'Student attendance saved for {post_date.strftime("%d %b %Y")}.')
        redirect_url = f'{request.path}?date={post_date.strftime("%Y-%m-%d")}'
        if post_course:
            redirect_url += f'&course={post_course}'
        if post_batch:
            redirect_url += f'&batch={post_batch}'
        return redirect(redirect_url)

    if request.GET.get('export') == 'csv':
        return _export_student_attendance_csv(students, selected_month)

    existing_map = {
        att.student_id: att
        for att in StudentAttendance.objects.filter(date=selected_date, student__in=students)
    }
    daily_rows = []
    counts = {'present': 0, 'absent': 0, 'late': 0, 'unmarked': 0}
    for st in students:
        att = existing_map.get(st.id)
        current_status = att.status if att else ''
        if current_status in counts:
            counts[current_status] += 1
        else:
            counts['unmarked'] += 1
        parent_num = ''.join(ch for ch in (st.parent_phone or st.phone) if ch.isdigit())
        wa_text = (
            f"Dear {st.parent_name or 'Parent'}, your ward {st.full_name} ({st.reg_no}) "
            f"was marked ABSENT on {selected_date.strftime('%d %b %Y')} for {st.course.name} at Netaji Institute."
        )
        daily_rows.append({
            'student': st,
            'att': att,
            'status': current_status or StudentAttendance.STATUS_PRESENT,
            'is_marked': att is not None,
            'remarks': att.remarks if att else '',
            'parent_notified': att.parent_notified if att else False,
            'wa_url': f'https://wa.me/{parent_num}?text={quote(wa_text)}' if parent_num else '',
        })

    year_num = int(selected_month[:4])
    month_num = int(selected_month[5:7])
    monthly_records = StudentAttendance.objects.filter(
        student__in=students, date__year=year_num, date__month=month_num
    )
    monthly_agg = {}
    for rec in monthly_records:
        bucket = monthly_agg.setdefault(rec.student_id, {'present': 0, 'late': 0, 'absent': 0})
        if rec.status in bucket:
            bucket[rec.status] += 1

    monthly_rows = []
    for st in students:
        b = monthly_agg.get(st.id, {'present': 0, 'late': 0, 'absent': 0})
        total_days = b['present'] + b['late'] + b['absent']
        attended = b['present'] + b['late']
        pct = round((attended / total_days) * 100) if total_days > 0 else 0
        monthly_rows.append({
            'student': st,
            'present': b['present'],
            'late': b['late'],
            'absent': b['absent'],
            'total_days': total_days,
            'pct': pct,
        })

    return render(
        request,
        'institute/attendance/students.html',
        {
            'nav_active': 'student_attendance',
            'tab': tab,
            'selected_date': selected_date,
            'selected_month': selected_month,
            'selected_month_label': _month_display(selected_month),
            'courses': Course.objects.filter(is_active=True),
            'batches': Batch.objects.filter(is_active=True).select_related('course'),
            'selected_course': course_id,
            'selected_batch': batch_id,
            'daily_rows': daily_rows,
            'counts': counts,
            'monthly_rows': monthly_rows,
        },
    )


@require_POST
def notify_parent_absence(request, pk):
    att = get_object_or_404(StudentAttendance.objects.select_related('student', 'student__course'), pk=pk)
    att.parent_notified = True
    att.notified_at = timezone.now()
    att.save(update_fields=['parent_notified', 'notified_at'])
    phone = att.student.parent_phone or att.student.phone
    messages.success(
        request,
        f'Absence alert logged for {att.student.parent_name or "Parent"} ({phone}) regarding {att.student.full_name} on {att.date.strftime("%d %b %Y")}.',
    )
    return redirect(f'/attendance/students/?date={att.date.strftime("%Y-%m-%d")}')


def _export_student_attendance_csv(students, month_str: str) -> HttpResponse:
    year_num = int(month_str[:4])
    month_num = int(month_str[5:7])
    records = StudentAttendance.objects.filter(
        student__in=students, date__year=year_num, date__month=month_num
    )
    agg = {}
    for rec in records:
        b = agg.setdefault(rec.student_id, {'present': 0, 'late': 0, 'absent': 0})
        if rec.status in b:
            b[rec.status] += 1

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="student_attendance_{month_str}.csv"'
    writer = csv.writer(response)
    writer.writerow(['Reg No', 'Student Name', 'Course', 'Batch', 'Month', 'Present', 'Late', 'Absent', 'Total Marked', 'Attendance %'])
    for st in students:
        b = agg.get(st.id, {'present': 0, 'late': 0, 'absent': 0})
        total = b['present'] + b['late'] + b['absent']
        pct = round(((b['present'] + b['late']) / total) * 100, 1) if total else 0
        writer.writerow([st.reg_no, st.full_name, st.course.code, st.batch.name if st.batch else '-', month_str, b['present'], b['late'], b['absent'], total, f'{pct}%'])
    return response


# ---------------------------------------------------------------------------
# Staff Attendance
# ---------------------------------------------------------------------------
def staff_attendance(request):
    selected_date = _parse_date(request.GET.get('date'))
    selected_month = _parse_month(request.GET.get('month') or selected_date.strftime('%Y-%m'))
    tab = request.GET.get('tab', 'daily')
    if tab not in ('daily', 'monthly'):
        tab = 'daily'

    staff_members = list(Staff.objects.filter(status=Staff.STATUS_ACTIVE).order_by('full_name'))

    if request.method == 'POST':
        post_date = _parse_date(request.POST.get('date'))
        valid_statuses = {c[0] for c in StaffAttendance.STATUS_CHOICES}
        with transaction.atomic():
            for member in staff_members:
                status_val = request.POST.get(f'status_{member.id}')
                if status_val in valid_statuses:
                    cin = _parse_time(request.POST.get(f'check_in_{member.id}', '').strip())
                    cout = _parse_time(request.POST.get(f'check_out_{member.id}', '').strip())
                    remarks_val = request.POST.get(f'remarks_{member.id}', '').strip()[:200]
                    StaffAttendance.objects.update_or_create(
                        staff=member,
                        date=post_date,
                        defaults={'status': status_val, 'check_in': cin, 'check_out': cout, 'remarks': remarks_val},
                    )
        messages.success(request, f'Staff attendance saved for {post_date.strftime("%d %b %Y")}.')
        return redirect(f'{request.path}?date={post_date.strftime("%Y-%m-%d")}')

    if request.GET.get('export') == 'csv':
        return _export_staff_attendance_csv(staff_members, selected_month)

    existing_map = {
        att.staff_id: att
        for att in StaffAttendance.objects.filter(date=selected_date, staff__in=staff_members)
    }
    daily_rows = []
    counts = {'present': 0, 'half_day': 0, 'absent': 0, 'leave': 0, 'unmarked': 0}
    for member in staff_members:
        att = existing_map.get(member.id)
        current_status = att.status if att else ''
        if current_status in counts:
            counts[current_status] += 1
        else:
            counts['unmarked'] += 1
        daily_rows.append({
            'member': member,
            'status': current_status or StaffAttendance.STATUS_PRESENT,
            'is_marked': att is not None,
            'check_in': att.check_in.strftime('%H:%M') if att and att.check_in else '09:00',
            'check_out': att.check_out.strftime('%H:%M') if att and att.check_out else '17:30',
            'remarks': att.remarks if att else '',
        })

    year_num = int(selected_month[:4])
    month_num = int(selected_month[5:7])
    monthly_records = StaffAttendance.objects.filter(
        staff__in=staff_members, date__year=year_num, date__month=month_num
    )
    monthly_agg = {}
    for rec in monthly_records:
        b = monthly_agg.setdefault(rec.staff_id, {'present': 0, 'half_day': 0, 'absent': 0, 'leave': 0})
        if rec.status in b:
            b[rec.status] += 1

    monthly_rows = []
    for member in staff_members:
        b = monthly_agg.get(member.id, {'present': 0, 'half_day': 0, 'absent': 0, 'leave': 0})
        effective_days = b['present'] + (0.5 * b['half_day'])
        monthly_rows.append({
            'member': member,
            'present': b['present'],
            'half_day': b['half_day'],
            'absent': b['absent'],
            'leave': b['leave'],
            'effective_days': effective_days,
        })

    return render(
        request,
        'institute/attendance/staff.html',
        {
            'nav_active': 'staff_attendance',
            'tab': tab,
            'selected_date': selected_date,
            'selected_month': selected_month,
            'selected_month_label': _month_display(selected_month),
            'daily_rows': daily_rows,
            'counts': counts,
            'monthly_rows': monthly_rows,
        },
    )


def _export_staff_attendance_csv(staff_members, month_str: str) -> HttpResponse:
    year_num = int(month_str[:4])
    month_num = int(month_str[5:7])
    records = StaffAttendance.objects.filter(
        staff__in=staff_members, date__year=year_num, date__month=month_num
    )
    agg = {}
    for rec in records:
        b = agg.setdefault(rec.staff_id, {'present': 0, 'half_day': 0, 'absent': 0, 'leave': 0})
        if rec.status in b:
            b[rec.status] += 1

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="staff_attendance_{month_str}.csv"'
    writer = csv.writer(response)
    writer.writerow(['Emp Code', 'Staff Name', 'Role', 'Month', 'Present', 'Half Day', 'Absent', 'Leave', 'Effective Days'])
    for member in staff_members:
        b = agg.get(member.id, {'present': 0, 'half_day': 0, 'absent': 0, 'leave': 0})
        effective = b['present'] + (0.5 * b['half_day'])
        writer.writerow([member.emp_code, member.full_name, member.role, month_str, b['present'], b['half_day'], b['absent'], b['leave'], effective])
    return response


# ---------------------------------------------------------------------------
# B. Monthly Fees, Late Fees, Reminders & Receipts
# ---------------------------------------------------------------------------
def fee_list(request):
    selected_month = _parse_month(request.GET.get('month'))
    status = request.GET.get('status', '').strip()
    fee_type = request.GET.get('fee_type', '').strip()
    course_id = request.GET.get('course', '').strip()
    q = request.GET.get('q', '').strip()

    base_qs = MonthlyFee.objects.filter(month=selected_month).select_related('student', 'student__course')
    if course_id:
        base_qs = base_qs.filter(student__course_id=course_id)
    if fee_type:
        base_qs = base_qs.filter(fee_type=fee_type)
    if q:
        base_qs = base_qs.filter(
            Q(student__reg_no__icontains=q)
            | Q(student__full_name__icontains=q)
            | Q(student__phone__icontains=q)
        )

    all_for_month = list(base_qs)
    totals = {
        'total_fee': Decimal('0.00'),
        'late_fee': Decimal('0.00'),
        'discount': Decimal('0.00'),
        'net_payable': Decimal('0.00'),
        'paid': Decimal('0.00'),
        'due': Decimal('0.00'),
        'paid_count': 0,
        'partial_count': 0,
        'pending_count': 0,
    }
    for mf in all_for_month:
        totals['total_fee'] += mf.total_fee
        totals['late_fee'] += mf.late_fee
        totals['discount'] += mf.discount
        totals['net_payable'] += mf.net_payable
        totals['paid'] += mf.paid_amount
        totals['due'] += mf.balance_due
        if mf.status == MonthlyFee.STATUS_PAID:
            totals['paid_count'] += 1
        elif mf.status == MonthlyFee.STATUS_PARTIAL:
            totals['partial_count'] += 1
        else:
            totals['pending_count'] += 1

    totals['collection_pct'] = (
        round((totals['paid'] / totals['net_payable']) * 100)
        if totals['net_payable'] > 0
        else 0
    )

    fees_qs = base_qs
    if status:
        fees_qs = fees_qs.filter(status=status)

    if request.GET.get('export') == 'csv':
        return _export_monthly_fees_csv(fees_qs, selected_month)

    fees_list = list(fees_qs.prefetch_related('payments'))
    for mf in fees_list:
        num = ''.join(ch for ch in (mf.student.parent_phone or mf.student.phone) if ch.isdigit())
        msg = (
            f"Hello {mf.student.parent_name or mf.student.full_name}, gentle reminder from Netaji Institute: "
            f"{mf.get_fee_type_display()} for {mf.month_label} ({mf.student.full_name}) has a pending balance of "
            f"Rs.{mf.balance_due:.0f} (Due: {mf.due_date.strftime('%d %b %Y')}). Please pay via UPI or Cash."
        )
        mf.whatsapp_url = f'https://wa.me/{num}?text={quote(msg)}' if num else ''

    return render(
        request,
        'institute/fees/list.html',
        {
            'nav_active': 'fees',
            'selected_month': selected_month,
            'selected_month_label': _month_display(selected_month),
            'fees': fees_list,
            'totals': totals,
            'courses': Course.objects.filter(is_active=True),
            'selected_course': course_id,
            'selected_status': status,
            'selected_fee_type': fee_type,
            'q': q,
        },
    )


def _export_monthly_fees_csv(fees_qs, month_str: str) -> HttpResponse:
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="monthly_fees_{month_str}.csv"'
    writer = csv.writer(response)
    writer.writerow(['Reg No', 'Student Name', 'Phone', 'Course', 'Month', 'Fee Type', 'Fee', 'Late Fee', 'Discount', 'Net Payable', 'Paid', 'Balance Due', 'Due Date', 'Status'])
    for mf in fees_qs:
        writer.writerow([
            mf.student.reg_no,
            mf.student.full_name,
            mf.student.phone,
            mf.student.course.code,
            mf.month,
            mf.get_fee_type_display(),
            mf.total_fee,
            mf.late_fee,
            mf.discount,
            mf.net_payable,
            mf.paid_amount,
            mf.balance_due,
            mf.due_date.strftime('%Y-%m-%d'),
            mf.get_status_display(),
        ])
    return response


@require_POST
def fee_generate(request):
    month_str = _parse_month(request.POST.get('month'))
    created_count = _ensure_monthly_fees(month_str)
    if created_count:
        messages.success(request, f'Generated {created_count} monthly fee record(s) for {_month_display(month_str)}.')
    else:
        messages.info(request, f'All active students already have fee entries for {_month_display(month_str)}.')
    return redirect(f'/fees/?month={month_str}')


@require_POST
def fee_remind(request, pk):
    mf = get_object_or_404(MonthlyFee.objects.select_related('student'), pk=pk)
    mf.reminder_sent_at = timezone.now()
    mf.reminder_count += 1
    mf.save(update_fields=['reminder_sent_at', 'reminder_count'])
    messages.success(
        request,
        f'Fee reminder #{mf.reminder_count} logged for {mf.student.full_name} (Due: ₹{mf.balance_due:.0f}).',
    )
    return redirect(f'/fees/?month={mf.month}')


def fee_pay(request, pk):
    monthly_fee = get_object_or_404(MonthlyFee.objects.select_related('student', 'student__course'), pk=pk)
    if request.method == 'POST':
        form = FeePaymentForm(request.POST)
        if form.is_valid():
            payment = form.save(commit=False)
            payment.monthly_fee = monthly_fee
            payment.save()
            messages.success(request, f'Payment of ₹{payment.amount} recorded! Receipt #{payment.receipt_no}')
            return redirect('payment_receipt', pk=payment.pk)
    else:
        default_amount = monthly_fee.balance_due if monthly_fee.balance_due > 0 else monthly_fee.net_payable
        form = FeePaymentForm(
            initial={'amount': default_amount, 'paid_on': timezone.localdate(), 'payment_mode': 'UPI'}
        )

    return render(
        request,
        'institute/fees/pay.html',
        {
            'nav_active': 'fees',
            'monthly_fee': monthly_fee,
            'form': form,
            'payments': monthly_fee.payments.all(),
        },
    )


def fee_adjust(request, pk):
    monthly_fee = get_object_or_404(MonthlyFee.objects.select_related('student', 'student__course'), pk=pk)
    if request.method == 'POST':
        form = MonthlyFeeAdjustForm(request.POST, instance=monthly_fee)
        if form.is_valid():
            mf = form.save(commit=False)
            mf.save()
            mf.recalculate(save=True)
            messages.success(request, f'Updated fee details for {mf.student.full_name} ({mf.month_label}).')
            return redirect(f'/fees/?month={mf.month}')
    else:
        form = MonthlyFeeAdjustForm(instance=monthly_fee)

    return render(
        request,
        'institute/fees/adjust.html',
        {'nav_active': 'fees', 'monthly_fee': monthly_fee, 'form': form},
    )


def fee_detail(request, pk):
    monthly_fee = get_object_or_404(MonthlyFee.objects.select_related('student', 'student__course'), pk=pk)
    return render(
        request,
        'institute/fees/detail.html',
        {'nav_active': 'fees', 'monthly_fee': monthly_fee, 'payments': monthly_fee.payments.all()},
    )


def payment_receipt(request, pk):
    payment = get_object_or_404(
        FeePayment.objects.select_related('monthly_fee', 'monthly_fee__student', 'monthly_fee__student__course'),
        pk=pk,
    )
    return render(
        request,
        'institute/fees/receipt.html',
        {
            'nav_active': 'fees',
            'payment': payment,
            'monthly_fee': payment.monthly_fee,
            'student': payment.monthly_fee.student,
        },
    )


# ---------------------------------------------------------------------------
# E. Finance & Expenses (Daily Cash Balance + Monthly Profit & Expense Report)
# ---------------------------------------------------------------------------
def finance_dashboard(request):
    selected_month = _parse_month(request.GET.get('month'))
    selected_date = _parse_date(request.GET.get('date'))
    category_filter = request.GET.get('category', '').strip()
    year_num = int(selected_month[:4])
    month_num = int(selected_month[5:7])

    # Daily Cash Balance for selected_date
    day_collections = (
        FeePayment.objects.filter(paid_on=selected_date).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    )
    day_cash_collections = (
        FeePayment.objects.filter(paid_on=selected_date, payment_mode='Cash').aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    day_expenses = (
        Expense.objects.filter(expense_date=selected_date).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    )
    day_cash_expenses = (
        Expense.objects.filter(expense_date=selected_date, payment_mode='Cash').aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    day_salaries = (
        SalaryPayment.objects.filter(paid_on=selected_date).aggregate(total=Sum('net_paid'))['total'] or Decimal('0.00')
    )
    day_advances = (
        SalaryAdvance.objects.filter(advance_date=selected_date).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    )
    daily_net_balance = day_collections - day_expenses - day_salaries - day_advances

    # Monthly P&L
    month_income = (
        FeePayment.objects.filter(paid_on__year=year_num, paid_on__month=month_num).aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    month_expenses_qs = Expense.objects.filter(expense_date__year=year_num, expense_date__month=month_num)
    month_expenses_total = month_expenses_qs.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    month_salaries_total = (
        SalaryPayment.objects.filter(month=selected_month).aggregate(total=Sum('net_paid'))['total'] or Decimal('0.00')
    )
    month_advances_total = (
        SalaryAdvance.objects.filter(month=selected_month).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    )
    month_total_outflow = month_expenses_total + month_salaries_total + month_advances_total
    month_profit = month_income - month_total_outflow

    # Category Breakdown
    cat_rows = list(
        month_expenses_qs.values('category').annotate(total=Sum('amount')).order_by('-total')
    )

    expenses_list = month_expenses_qs.order_by('-expense_date', '-id')
    if category_filter:
        expenses_list = expenses_list.filter(category=category_filter)

    return render(
        request,
        'institute/finance/dashboard.html',
        {
            'nav_active': 'finance',
            'selected_month': selected_month,
            'selected_month_label': _month_display(selected_month),
            'selected_date': selected_date,
            'day_collections': day_collections,
            'day_cash_collections': day_cash_collections,
            'day_expenses': day_expenses,
            'day_cash_expenses': day_cash_expenses,
            'day_salaries': day_salaries,
            'day_advances': day_advances,
            'daily_net_balance': daily_net_balance,
            'month_income': month_income,
            'month_expenses_total': month_expenses_total,
            'month_salaries_total': month_salaries_total,
            'month_advances_total': month_advances_total,
            'month_total_outflow': month_total_outflow,
            'month_profit': month_profit,
            'cat_rows': cat_rows,
            'expenses_list': expenses_list,
            'categories': [c[0] for c in Expense.CATEGORY_CHOICES],
            'selected_category': category_filter,
        },
    )


def expense_create(request):
    if request.method == 'POST':
        form = ExpenseForm(request.POST)
        if form.is_valid():
            exp = form.save()
            messages.success(request, f'Expense "{exp.title}" (₹{exp.amount}) recorded.')
            return redirect(f'/finance/?month={exp.expense_date.strftime("%Y-%m")}&date={exp.expense_date.strftime("%Y-%m-%d")}')
    else:
        form = ExpenseForm(initial={'expense_date': timezone.localdate(), 'payment_mode': 'Cash'})
    return render(
        request,
        'institute/finance/expense_form.html',
        {'nav_active': 'finance', 'form': form, 'is_edit': False},
    )


def expense_edit(request, pk):
    exp = get_object_or_404(Expense, pk=pk)
    if request.method == 'POST':
        form = ExpenseForm(request.POST, instance=exp)
        if form.is_valid():
            exp = form.save()
            messages.success(request, f'Updated expense "{exp.title}".')
            return redirect(f'/finance/?month={exp.expense_date.strftime("%Y-%m")}')
    else:
        form = ExpenseForm(instance=exp)
    return render(
        request,
        'institute/finance/expense_form.html',
        {'nav_active': 'finance', 'form': form, 'expense': exp, 'is_edit': True},
    )


@require_POST
def expense_delete(request, pk):
    exp = get_object_or_404(Expense, pk=pk)
    month_str = exp.expense_date.strftime('%Y-%m')
    title = exp.title
    exp.delete()
    messages.success(request, f'Deleted expense "{title}".')
    return redirect(f'/finance/?month={month_str}')


# ---------------------------------------------------------------------------
# F. Reports Center
# ---------------------------------------------------------------------------
def reports_center(request):
    selected_month = _parse_month(request.GET.get('month'))
    year_num = int(selected_month[:4])
    month_num = int(selected_month[5:7])

    total_students = Student.objects.count()
    active_students = Student.objects.filter(status=Student.STATUS_ACTIVE).count()
    pending_students = Student.objects.filter(status=Student.STATUS_PENDING).count()
    left_students = Student.objects.filter(status=Student.STATUS_LEFT).count()
    new_registrations = Student.objects.filter(admission_date__year=year_num, admission_date__month=month_num).count()

    month_fees = MonthlyFee.objects.filter(month=selected_month).select_related('student', 'student__course')
    billed_total = sum((mf.net_payable for mf in month_fees), Decimal('0.00'))
    collected_this_month = sum((mf.paid_amount for mf in month_fees), Decimal('0.00'))
    outstanding_fees = sum((mf.balance_due for mf in month_fees), Decimal('0.00'))

    cash_received_month = (
        FeePayment.objects.filter(paid_on__year=year_num, paid_on__month=month_num).aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    staff_salary_total = (
        SalaryPayment.objects.filter(month=selected_month).aggregate(total=Sum('net_paid'))['total'] or Decimal('0.00')
    )
    staff_salary_commitment = (
        Staff.objects.filter(status=Staff.STATUS_ACTIVE).aggregate(total=Sum('monthly_salary'))['total'] or Decimal('0.00')
    )
    expenses_total = (
        Expense.objects.filter(expense_date__year=year_num, expense_date__month=month_num).aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    net_monthly_income = cash_received_month - staff_salary_total - expenses_total

    # Student Attendance summary for selected month
    att_qs = StudentAttendance.objects.filter(date__year=year_num, date__month=month_num)
    att_total = att_qs.count()
    att_present = att_qs.filter(status__in=[StudentAttendance.STATUS_PRESENT, StudentAttendance.STATUS_LATE]).count()
    overall_att_pct = round((att_present / att_total) * 100) if att_total else 0

    # Course-wise Report
    course_reports = []
    for course in Course.objects.all().order_by('name'):
        c_active = course.students.filter(status=Student.STATUS_ACTIVE).count()
        c_new = course.students.filter(admission_date__year=year_num, admission_date__month=month_num).count()
        c_fees = [mf for mf in month_fees if mf.student.course_id == course.id]
        c_billed = sum((mf.net_payable for mf in c_fees), Decimal('0.00'))
        c_collected = sum((mf.paid_amount for mf in c_fees), Decimal('0.00'))
        c_outstanding = sum((mf.balance_due for mf in c_fees), Decimal('0.00'))
        c_att = att_qs.filter(student__course=course)
        c_att_total = c_att.count()
        c_att_p = c_att.filter(status__in=[StudentAttendance.STATUS_PRESENT, StudentAttendance.STATUS_LATE]).count()
        c_att_pct = round((c_att_p / c_att_total) * 100) if c_att_total else 0
        course_reports.append({
            'course': course,
            'active_students': c_active,
            'new_registrations': c_new,
            'billed': c_billed,
            'collected': c_collected,
            'outstanding': c_outstanding,
            'att_pct': c_att_pct,
        })

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="institute_course_report_{selected_month}.csv"'
        writer = csv.writer(response)
        writer.writerow(['Course Code', 'Course Name', 'Active Students', 'New Registrations', 'Billed', 'Collected', 'Outstanding', 'Attendance %'])
        for r in course_reports:
            writer.writerow([
                r['course'].code, r['course'].name, r['active_students'], r['new_registrations'],
                r['billed'], r['collected'], r['outstanding'], f"{r['att_pct']}%"
            ])
        return response

    expense_breakdown = list(
        Expense.objects.filter(expense_date__year=year_num, expense_date__month=month_num)
        .values('category')
        .annotate(total=Sum('amount'))
        .order_by('-total')
    )

    return render(
        request,
        'institute/reports/index.html',
        {
            'nav_active': 'reports',
            'selected_month': selected_month,
            'selected_month_label': _month_display(selected_month),
            'total_students': total_students,
            'active_students': active_students,
            'pending_students': pending_students,
            'left_students': left_students,
            'new_registrations': new_registrations,
            'billed_total': billed_total,
            'collected_this_month': collected_this_month,
            'outstanding_fees': outstanding_fees,
            'cash_received_month': cash_received_month,
            'staff_salary_total': staff_salary_total,
            'staff_salary_commitment': staff_salary_commitment,
            'expenses_total': expenses_total,
            'net_monthly_income': net_monthly_income,
            'overall_att_pct': overall_att_pct,
            'att_total': att_total,
            'course_reports': course_reports,
            'expense_breakdown': expense_breakdown,
        },
    )
