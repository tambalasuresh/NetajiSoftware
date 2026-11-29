import csv
from datetime import date
from decimal import Decimal
from django.contrib import messages
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify

from billing.services import CUSTOM_NEED_TEMPLATES, create_custom_need_from_template
from core.decorators import module_required, role_required, subscription_required
from core.forms import InstituteProfileForm
from workspace.forms import (
    BatchForm,
    CourseForm,
    CustomNeedFieldForm,
    CustomNeedForm,
    ExamForm,
    ExamQuestionForm,
    ExamSubjectPaperForm,
    ExpenseForm,
    ModuleSubFieldForm,
    SalaryPayoutForm,
    StaffForm,
    StudentFeeForm,
    StudentForm,
    SubjectForm,
)
from workspace.models import (
    Batch,
    Course,
    CustomNeed,
    CustomNeedEntry,
    CustomNeedField,
    Exam,
    ExamAnswer,
    ExamAttempt,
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


def _slugify_key(label, existing_keys):
    base = slugify(label).replace('-', '_')[:60] or 'field'
    candidate = base
    idx = 2
    while candidate in existing_keys:
        candidate = f'{base}_{idx}'
        idx += 1
    return candidate


def _extract_subfield_values(post_data, subfields, prefix='subfield_'):
    """Extract and validate dynamic sub-field values from POST data."""
    data = {}
    errors = []
    today = timezone.localdate()
    for sf in subfields:
        raw = post_data.get(f'{prefix}{sf.key}')
        if sf.field_type == 'boolean':
            val = 'Yes' if raw in ('on', 'true', '1', 'Yes') else 'No'
        else:
            val = (raw or '').strip()
        if sf.is_required and not val:
            errors.append(f'"{sf.label}" is required.')
        if sf.field_type == 'date' and val:
            try:
                parsed = date.fromisoformat(val)
                if parsed < today:
                    errors.append(f'"{sf.label}" must be today or a future date.')
            except ValueError:
                errors.append(f'"{sf.label}" must be a valid date.')
        data[sf.key] = val
    return data, errors


def _month_bounds(ref_date=None):
    ref = ref_date or timezone.localdate()
    start = ref.replace(day=1)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


@subscription_required
def dashboard(request):
    institute = request.institute
    today = timezone.localdate()
    m_start, m_end = _month_bounds(today)

    if request.method == 'POST' and request.POST.get('action') == 'update_profile':
        if not request.membership.can_manage_modules():
            messages.error(request, 'Only Owner or Admin can edit institute details.')
            return redirect('workspace_dashboard')
        profile_form = InstituteProfileForm(request.POST, request.FILES, instance=institute)
        if profile_form.is_valid():
            profile_form.save()
            messages.success(request, 'Institute details and logo updated!')
            return redirect('workspace_dashboard')
    else:
        profile_form = InstituteProfileForm(instance=institute)

    active_students = Student.objects.filter(institute=institute, status='active').count()
    courses_count = Course.objects.filter(institute=institute, is_active=True).count()
    staff_count = StaffMember.objects.filter(institute=institute, is_active=True).count()
    custom_needs = list(CustomNeed.objects.filter(institute=institute, is_active=True))

    month_fees = StudentFee.objects.filter(
        institute=institute, billing_month__gte=m_start, billing_month__lt=m_end
    )
    fee_collected = month_fees.aggregate(total=Sum('amount_paid'))['total'] or Decimal('0.00')
    pending_records = StudentFee.objects.filter(institute=institute).exclude(payment_status='paid')
    fee_pending = sum((r.balance_due for r in pending_records), Decimal('0.00'))

    month_expenses = (
        Expense.objects.filter(
            institute=institute, expense_date__gte=m_start, expense_date__lt=m_end
        ).aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    month_salaries = (
        SalaryPayout.objects.filter(
            institute=institute, paid_on__gte=m_start, paid_on__lt=m_end
        ).aggregate(total=Sum('net_paid'))['total']
        or Decimal('0.00')
    )

    today_att = StudentAttendance.objects.filter(institute=institute, date=today)
    att_total = today_att.count()
    att_present = today_att.filter(status__in=['present', 'late']).count()
    att_pct = round((att_present / att_total) * 100) if att_total else None

    recent_fees = list(
        StudentFee.objects.select_related('student')
        .filter(institute=institute)
        .order_by('-created_at')[:5]
    )

    setup_steps = [
        {'label': 'Add at least 1 Course', 'done': courses_count > 0, 'url': '/app/courses/'},
        {'label': 'Enroll your first Student', 'done': active_students > 0, 'url': '/app/students/'},
        {'label': 'Collect or generate a Monthly Fee', 'done': StudentFee.objects.filter(institute=institute).exists(), 'url': '/app/fees/'},
        {'label': 'Create a Custom Need tracker', 'done': len(custom_needs) > 0, 'url': '/app/custom-needs/'},
    ]

    return render(
        request,
        'workspace/dashboard.html',
        {
            'stats': {
                'active_students': active_students,
                'courses_count': courses_count,
                'staff_count': staff_count,
                'custom_needs_count': len(custom_needs),
                'fee_collected': fee_collected,
                'fee_pending': fee_pending,
                'net_cashflow': fee_collected - month_expenses - month_salaries,
                'att_pct': att_pct,
                'att_total': att_total,
            },
            'recent_fees': recent_fees,
            'custom_needs': custom_needs[:4],
            'setup_steps': setup_steps,
            'setup_done_count': sum(1 for s in setup_steps if s['done']),
            'profile_form': profile_form,
        },
    )


@module_required('courses')
def courses_list(request):
    institute = request.institute
    courses = Course.objects.filter(institute=institute).prefetch_related('batches')
    subfields = list(ModuleSubField.objects.filter(institute=institute, target_module='courses'))

    if request.method == 'POST':
        form_type = request.POST.get('form_type', 'course')
        if form_type == 'course':
            cform = CourseForm(request.POST)
            extra, sf_errors = _extract_subfield_values(request.POST, subfields)
            for err in sf_errors:
                messages.error(request, err)
            if cform.is_valid() and not sf_errors:
                course = cform.save(commit=False)
                course.institute = institute
                course.extra_data = extra
                course.save()
                messages.success(request, f'Course "{course.name}" ({course.code}) saved.')
                return redirect('courses_list')
            bform = BatchForm(institute)
        else:
            bform = BatchForm(institute, request.POST)
            if bform.is_valid():
                batch = bform.save(commit=False)
                batch.institute = institute
                batch.save()
                messages.success(request, f'Batch "{batch.name}" added.')
                return redirect('courses_list')
            cform = CourseForm()
    else:
        cform = CourseForm()
        bform = BatchForm(institute)

    return render(
        request,
        'workspace/courses.html',
        {'courses': courses, 'course_form': cform, 'batch_form': bform, 'subfields': subfields},
    )


@module_required('students')
def students_list(request):
    institute = request.institute
    sub = request.subscription
    q = (request.GET.get('q') or '').strip()
    status_filter = request.GET.get('status', '')
    subfields = list(ModuleSubField.objects.filter(institute=institute, target_module='students'))

    qs = Student.objects.select_related('course', 'batch').filter(institute=institute)
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(student_id__icontains=q) | Q(phone__icontains=q))
    if status_filter:
        qs = qs.filter(status=status_filter)

    max_students = sub.plan.max_students if sub else 0
    current_count = Student.objects.filter(institute=institute).exclude(status='left').count()
    limit_reached = max_students > 0 and current_count >= max_students

    if request.method == 'POST':
        if limit_reached:
            messages.error(
                request,
                f'Your {sub.plan.name} plan allows up to {max_students} active students. Upgrade your plan in Billing to add more.',
            )
            return redirect('billing_overview')
        form = StudentForm(institute, request.POST)
        extra, sf_errors = _extract_subfield_values(request.POST, subfields)
        for err in sf_errors:
            messages.error(request, err)
        if form.is_valid() and not sf_errors:
            student = form.save(commit=False)
            student.institute = institute
            student.extra_data = extra
            student.save()
            messages.success(request, f'Student {student.student_id} ({student.full_name}) enrolled.')
            return redirect('students_list')
    else:
        form = StudentForm(institute)

    return render(
        request,
        'workspace/students.html',
        {
            'students': qs,
            'form': form,
            'subfields': subfields,
            'q': q,
            'status_filter': status_filter,
            'limit_reached': limit_reached,
            'max_students': max_students,
            'current_count': current_count,
        },
    )


@module_required('students')
def student_detail(request, student_id):
    institute = request.institute
    student = get_object_or_404(Student.objects.select_related('course', 'batch'), pk=student_id, institute=institute)
    subfields = list(ModuleSubField.objects.filter(institute=institute, target_module='students'))
    if request.method == 'POST':
        form = StudentForm(institute, request.POST, instance=student)
        extra, sf_errors = _extract_subfield_values(request.POST, subfields)
        for err in sf_errors:
            messages.error(request, err)
        if form.is_valid() and not sf_errors:
            updated = form.save(commit=False)
            updated.extra_data = extra
            updated.save()
            messages.success(request, 'Student profile updated.')
            return redirect('student_detail', student_id=student.id)
    else:
        form = StudentForm(institute, instance=student)

    fees = student.fees.all()[:12]
    attendance = student.attendance_records.all()[:20]
    exam_results = student.exam_results.select_related('exam', 'paper__subject').order_by('-exam__exam_date')[:15]
    return render(
        request,
        'workspace/student_detail.html',
        {
            'student': student,
            'form': form,
            'subfields': subfields,
            'fees': fees,
            'attendance': attendance,
            'exam_results': exam_results,
        },
    )


@module_required('fees')
def fees_list(request):
    institute = request.institute
    today = timezone.localdate()
    month_str = request.GET.get('month') or today.strftime('%Y-%m')
    try:
        yr, mo = map(int, month_str.split('-'))
        m_start = date(yr, mo, 1)
    except ValueError:
        m_start = today.replace(day=1)
        month_str = m_start.strftime('%Y-%m')
    _, m_end = _month_bounds(m_start)

    if request.method == 'POST':
        action = request.POST.get('action', 'record_fee')
        if action == 'generate_dues':
            active_students = Student.objects.select_related('course').filter(institute=institute, status='active')
            created_cnt = 0
            for stu in active_students:
                fee_amt = stu.effective_monthly_fee
                if fee_amt <= 0:
                    continue
                exists = StudentFee.objects.filter(
                    institute=institute,
                    student=stu,
                    fee_type='monthly',
                    billing_month__gte=m_start,
                    billing_month__lt=m_end,
                ).exists()
                if not exists:
                    StudentFee.objects.create(
                        institute=institute,
                        student=stu,
                        billing_month=m_start,
                        fee_type='monthly',
                        amount_due=fee_amt,
                        amount_paid=Decimal('0.00'),
                        notes=f'Monthly tuition for {m_start.strftime("%b %Y")}',
                    )
                    created_cnt += 1
            messages.success(request, f'Generated {created_cnt} monthly fee due(s) for {m_start.strftime("%B %Y")}.')
            return redirect(f'/app/fees/?month={month_str}')

        elif action == 'quick_pay':
            fee = get_object_or_404(StudentFee, pk=request.POST.get('fee_id'), institute=institute)
            add_amt = Decimal(request.POST.get('pay_amount') or '0')
            if add_amt > 0:
                fee.amount_paid += add_amt
                fee.payment_method = request.POST.get('payment_method', fee.payment_method)
                fee.paid_on = timezone.localdate()
                fee.save()
                messages.success(request, f'Recorded ₹{add_amt} on receipt {fee.receipt_no}.')
            return redirect(f'/app/fees/?month={month_str}')

        else:
            form = StudentFeeForm(institute, request.POST)
            if form.is_valid():
                fee = form.save(commit=False)
                fee.institute = institute
                fee.save()
                messages.success(request, f'Fee receipt {fee.receipt_no} saved.')
                return redirect(f'/app/fees/?month={month_str}')
    else:
        form = StudentFeeForm(institute, initial={'billing_month': m_start})

    fees = list(
        StudentFee.objects.select_related('student', 'student__course')
        .filter(institute=institute, billing_month__gte=m_start, billing_month__lt=m_end)
        .order_by('-created_at')
    )
    total_collected = sum((f.amount_paid for f in fees), Decimal('0.00'))
    total_pending = sum((f.balance_due for f in fees), Decimal('0.00'))

    return render(
        request,
        'workspace/fees.html',
        {
            'fees': fees,
            'form': form,
            'month_str': month_str,
            'm_start': m_start,
            'total_collected': total_collected,
            'total_pending': total_pending,
        },
    )


@module_required('fees')
def fee_receipt(request, fee_id):
    fee = get_object_or_404(
        StudentFee.objects.select_related('student', 'student__course', 'institute'),
        pk=fee_id,
        institute=request.institute,
    )
    return render(request, 'workspace/fee_receipt.html', {'fee': fee})


@module_required('attendance')
def attendance_view(request):
    institute = request.institute
    today = timezone.localdate()
    date_str = request.GET.get('date') or request.POST.get('date') or today.isoformat()
    try:
        selected_date = date.fromisoformat(date_str)
    except ValueError:
        selected_date = today

    batch_id = request.GET.get('batch') or request.POST.get('batch') or ''
    batches = Batch.objects.select_related('course').filter(institute=institute, is_active=True)

    students = Student.objects.select_related('course', 'batch').filter(institute=institute, status='active')
    if batch_id:
        students = students.filter(batch_id=batch_id)

    if request.method == 'POST':
        saved = 0
        for stu in students:
            st = request.POST.get(f'status_{stu.id}')
            if st in ('present', 'absent', 'late'):
                StudentAttendance.objects.update_or_create(
                    institute=institute,
                    student=stu,
                    date=selected_date,
                    defaults={
                        'status': st,
                        'remarks': (request.POST.get(f'remarks_{stu.id}') or '').strip(),
                    },
                )
                saved += 1
        messages.success(request, f'Saved attendance for {saved} student(s) on {selected_date}.')
        return redirect(f'/app/attendance/?date={selected_date.isoformat()}&batch={batch_id}')

    existing = {
        rec.student_id: rec
        for rec in StudentAttendance.objects.filter(institute=institute, date=selected_date)
    }
    rows = [
        {'student': stu, 'record': existing.get(stu.id)}
        for stu in students
    ]
    return render(
        request,
        'workspace/attendance.html',
        {
            'rows': rows,
            'batches': batches,
            'selected_date': selected_date,
            'batch_id': str(batch_id),
        },
    )


@module_required('staff')
def staff_list(request):
    institute = request.institute
    sub = request.subscription
    staff = StaffMember.objects.filter(institute=institute)
    payouts = SalaryPayout.objects.select_related('staff').filter(institute=institute)[:15]
    subfields = list(ModuleSubField.objects.filter(institute=institute, target_module='staff'))

    max_staff = sub.plan.max_staff if sub else 0
    current_staff_count = staff.filter(is_active=True).count()
    limit_reached = max_staff > 0 and current_staff_count >= max_staff

    if request.method == 'POST':
        form_type = request.POST.get('form_type', 'staff')
        if form_type == 'staff':
            if limit_reached:
                messages.error(request, f'Your {sub.plan.name} plan allows up to {max_staff} staff members.')
                return redirect('billing_overview')
            sform = StaffForm(request.POST)
            extra, sf_errors = _extract_subfield_values(request.POST, subfields)
            for err in sf_errors:
                messages.error(request, err)
            if sform.is_valid() and not sf_errors:
                member = sform.save(commit=False)
                member.institute = institute
                member.extra_data = extra
                member.save()
                messages.success(request, f'Staff member {member.full_name} added.')
                return redirect('staff_list')
            pform = SalaryPayoutForm(institute)
        else:
            pform = SalaryPayoutForm(institute, request.POST)
            if pform.is_valid():
                payout = pform.save(commit=False)
                payout.institute = institute
                payout.save()
                messages.success(request, f'Salary slip {payout.slip_no} recorded.')
                return redirect('staff_list')
            sform = StaffForm()
    else:
        sform = StaffForm()
        pform = SalaryPayoutForm(institute, initial={'salary_month': timezone.localdate().replace(day=1)})

    return render(
        request,
        'workspace/staff.html',
        {
            'staff': staff,
            'payouts': payouts,
            'staff_form': sform,
            'payout_form': pform,
            'subfields': subfields,
            'limit_reached': limit_reached,
            'max_staff': max_staff,
        },
    )


@module_required('finance')
def finance_view(request):
    institute = request.institute
    m_start, m_end = _month_bounds()

    if request.method == 'POST':
        form = ExpenseForm(request.POST)
        if form.is_valid():
            exp = form.save(commit=False)
            exp.institute = institute
            exp.save()
            messages.success(request, f'Expense "{exp.title}" logged.')
            return redirect('finance_view')
    else:
        form = ExpenseForm()

    expenses = Expense.objects.filter(institute=institute)[:30]
    month_income = (
        StudentFee.objects.filter(
            institute=institute, billing_month__gte=m_start, billing_month__lt=m_end
        ).aggregate(total=Sum('amount_paid'))['total']
        or Decimal('0.00')
    )
    month_expenses = (
        Expense.objects.filter(
            institute=institute, expense_date__gte=m_start, expense_date__lt=m_end
        ).aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    month_salaries = (
        SalaryPayout.objects.filter(
            institute=institute, paid_on__gte=m_start, paid_on__lt=m_end
        ).aggregate(total=Sum('net_paid'))['total']
        or Decimal('0.00')
    )

    return render(
        request,
        'workspace/finance.html',
        {
            'expenses': expenses,
            'form': form,
            'summary': {
                'income': month_income,
                'expenses': month_expenses,
                'salaries': month_salaries,
                'net': month_income - month_expenses - month_salaries,
            },
        },
    )


@module_required('reports')
def reports_view(request):
    institute = request.institute
    m_start, m_end = _month_bounds()

    export = request.GET.get('export')
    if export == 'students':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = f'attachment; filename="{institute.code}_students.csv"'
        writer = csv.writer(resp)
        writer.writerow(['Student ID', 'Full Name', 'Phone', 'Course', 'Batch', 'Status', 'Admission Date'])
        for s in Student.objects.select_related('course', 'batch').filter(institute=institute):
            writer.writerow([s.student_id, s.full_name, s.phone, s.course or '', s.batch or '', s.status, s.admission_date])
        return resp
    if export == 'fees':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = f'attachment; filename="{institute.code}_fees.csv"'
        writer = csv.writer(resp)
        writer.writerow(['Receipt No', 'Student ID', 'Student Name', 'Month', 'Due', 'Discount', 'Paid', 'Status'])
        for f in StudentFee.objects.select_related('student').filter(institute=institute):
            writer.writerow([f.receipt_no, f.student.student_id, f.student.full_name, f.billing_month, f.amount_due, f.discount, f.amount_paid, f.payment_status])
        return resp

    total_students = Student.objects.filter(institute=institute).count()
    active_students = Student.objects.filter(institute=institute, status='active').count()
    month_collected = (
        StudentFee.objects.filter(
            institute=institute, billing_month__gte=m_start, billing_month__lt=m_end
        ).aggregate(total=Sum('amount_paid'))['total']
        or Decimal('0.00')
    )
    all_pending = sum(
        (f.balance_due for f in StudentFee.objects.filter(institute=institute).exclude(payment_status='paid')),
        Decimal('0.00'),
    )
    course_breakdown = []
    for c in Course.objects.filter(institute=institute):
        course_breakdown.append({
            'course': c,
            'students': Student.objects.filter(institute=institute, course=c, status='active').count(),
        })

    return render(
        request,
        'workspace/reports.html',
        {
            'total_students': total_students,
            'active_students': active_students,
            'month_collected': month_collected,
            'all_pending': all_pending,
            'course_breakdown': course_breakdown,
        },
    )


@module_required('custom_needs')
def custom_needs_list(request):
    institute = request.institute
    sub = request.subscription
    needs = list(CustomNeed.objects.filter(institute=institute).prefetch_related('entries', 'fields'))

    max_needs = sub.plan.max_custom_needs if sub else 0
    limit_reached = max_needs > 0 and len(needs) >= max_needs

    if request.method == 'POST':
        if limit_reached:
            messages.error(request, f'Your {sub.plan.name} plan allows up to {max_needs} custom needs. Upgrade to add more.')
            return redirect('billing_overview')

        tpl_key = request.POST.get('template_key')
        if tpl_key:
            need = create_custom_need_from_template(institute, tpl_key)
            if need:
                messages.success(request, f'Added "{need.name}". Customize its sub-fields or add entries below.')
                return redirect('custom_need_fields', need_id=need.id)

        form = CustomNeedForm(request.POST)
        if form.is_valid():
            need = form.save(commit=False)
            need.institute = institute
            need.save()

            raw_fields = (form.cleaned_data.get('fields_list') or '').strip()
            existing_keys = set()
            labels = [x.strip() for x in raw_fields.split(',') if x.strip()][:10]
            for idx, label in enumerate(labels):
                key = _slugify_key(label, existing_keys)
                existing_keys.add(key)
                ftype = 'date' if 'date' in label.lower() else ('number' if any(w in label.lower() for w in ('fee', 'amount', 'price', 'capacity', 'marks', 'count')) else 'text')
                CustomNeedField.objects.create(
                    institute=institute,
                    need=need,
                    label=label,
                    key=key,
                    field_type=ftype,
                    display_order=idx + 1,
                )
            need.sync_schema_from_fields()
            messages.success(request, f'Main need "{need.name}" created! Now add or customize its sub-fields.')
            return redirect('custom_need_fields', need_id=need.id)
    else:
        form = CustomNeedForm()

    return render(
        request,
        'workspace/custom_needs.html',
        {
            'needs': needs,
            'form': form,
            'templates_catalog': CUSTOM_NEED_TEMPLATES,
            'limit_reached': limit_reached,
            'max_needs': max_needs,
        },
    )


@module_required('custom_needs')
def custom_need_fields(request, need_id):
    """Visual Sub-Field Builder inside a Main Custom Need."""
    institute = request.institute
    need = get_object_or_404(CustomNeed, pk=need_id, institute=institute)
    subfields = need.get_subfields()

    if request.method == 'POST':
        action = request.POST.get('action', 'add_field')
        if action == 'add_field':
            form = CustomNeedFieldForm(request.POST)
            if form.is_valid():
                sf = form.save(commit=False)
                sf.institute = institute
                sf.need = need
                existing = set(need.fields.values_list('key', flat=True))
                sf.key = _slugify_key(sf.label, existing)
                if not sf.display_order:
                    sf.display_order = need.fields.count() + 1
                sf.save()
                need.sync_schema_from_fields()
                messages.success(request, f'Added sub-field "{sf.label}" ({sf.get_field_type_display()}) inside {need.name}.')
                return redirect('custom_need_fields', need_id=need.id)
        elif action == 'delete_field':
            sf = get_object_or_404(CustomNeedField, pk=request.POST.get('field_id'), institute=institute, need=need)
            lbl = sf.label
            sf.delete()
            need.sync_schema_from_fields()
            messages.info(request, f'Removed sub-field "{lbl}".')
            return redirect('custom_need_fields', need_id=need.id)
        elif action == 'toggle_pin':
            need.pin_to_top = not need.pin_to_top
            need.save(update_fields=['pin_to_top'])
            messages.success(request, f'"{need.name}" is now {"pinned to top bar" if need.pin_to_top else "unpinned from top bar"}.')
            return redirect('custom_need_fields', need_id=need.id)
    else:
        form = CustomNeedFieldForm(initial={'display_order': len(subfields) + 1})

    return render(
        request,
        'workspace/custom_need_fields.html',
        {
            'need': need,
            'subfields': need.get_subfields(),
            'form': form,
        },
    )


@module_required('custom_needs')
def custom_need_detail(request, need_id):
    institute = request.institute
    need = get_object_or_404(CustomNeed, pk=need_id, institute=institute)
    subfields = need.get_subfields()

    if request.method == 'POST':
        action = request.POST.get('action', 'add_entry')
        if action == 'add_entry':
            title = (request.POST.get('title') or '').strip()
            data, sf_errors = _extract_subfield_values(request.POST, subfields, prefix='field_')
            if not title:
                messages.error(request, 'Title / Name is required.')
            elif sf_errors:
                for err in sf_errors:
                    messages.error(request, err)
            else:
                CustomNeedEntry.objects.create(
                    institute=institute,
                    need=need,
                    title=title,
                    data=data,
                    status=request.POST.get('status', 'active'),
                )
                messages.success(request, f'Added "{title}" to {need.name}.')
        elif action == 'update_status':
            entry = get_object_or_404(CustomNeedEntry, pk=request.POST.get('entry_id'), institute=institute, need=need)
            new_status = request.POST.get('status')
            if new_status in dict(CustomNeedEntry.STATUS_CHOICES):
                entry.status = new_status
                entry.save(update_fields=['status', 'updated_at'])
                messages.success(request, f'Updated "{entry.title}" status.')
        elif action == 'delete_entry':
            entry = get_object_or_404(CustomNeedEntry, pk=request.POST.get('entry_id'), institute=institute, need=need)
            entry.delete()
            messages.info(request, 'Entry removed.')
        return redirect('custom_need_detail', need_id=need.id)

    entries = need.entries.all()
    return render(
        request,
        'workspace/custom_need_detail.html',
        {
            'need': need,
            'subfields': subfields,
            'entries': entries,
            'status_choices': CustomNeedEntry.STATUS_CHOICES,
        },
    )


@role_required('owner', 'admin')
def module_subfields_view(request):
    """Create & manage custom sub-fields inside core modules (Students, Courses, Staff)."""
    institute = request.institute
    target = request.GET.get('module') or ''

    if request.method == 'POST':
        action = request.POST.get('action', 'add')
        if action == 'add':
            form = ModuleSubFieldForm(request.POST)
            if form.is_valid():
                sf = form.save(commit=False)
                sf.institute = institute
                existing = set(
                    ModuleSubField.objects.filter(
                        institute=institute, target_module=sf.target_module
                    ).values_list('key', flat=True)
                )
                sf.key = _slugify_key(sf.label, existing)
                if not sf.display_order:
                    sf.display_order = len(existing) + 1
                sf.save()
                messages.success(request, f'Added sub-field "{sf.label}" to {sf.get_target_module_display()}.')
                return redirect(f'/app/subfields/?module={sf.target_module}')
        elif action == 'delete':
            sf = get_object_or_404(ModuleSubField, pk=request.POST.get('field_id'), institute=institute)
            mod = sf.target_module
            sf.delete()
            messages.info(request, 'Sub-field removed.')
            return redirect(f'/app/subfields/?module={mod}')
    else:
        initial = {'target_module': target} if target in dict(ModuleSubField.TARGET_MODULES) else {}
        form = ModuleSubFieldForm(initial=initial)

    grouped = [
        {
            'key': mod_key,
            'label': mod_label,
            'fields': list(ModuleSubField.objects.filter(institute=institute, target_module=mod_key)),
        }
        for mod_key, mod_label in ModuleSubField.TARGET_MODULES
    ]
    return render(
        request,
        'workspace/module_subfields.html',
        {'form': form, 'grouped': grouped, 'target': target},
    )


@module_required('exams')
def exams_list(request):
    institute = request.institute
    exams = list(
        Exam.objects.select_related('course', 'batch')
        .prefetch_related('papers__subject', 'results')
        .filter(institute=institute)
    )
    subjects = list(Subject.objects.select_related('course').filter(institute=institute))

    if request.method == 'POST':
        form_type = request.POST.get('form_type', 'exam')
        if form_type == 'subject':
            sform = SubjectForm(institute, request.POST)
            if sform.is_valid():
                sub_obj = sform.save(commit=False)
                sub_obj.institute = institute
                sub_obj.save()
                messages.success(request, f'Subject "{sub_obj.name}" ({sub_obj.code}) added.')
                return redirect('exams_list')
            eform = ExamForm(institute)
        else:
            eform = ExamForm(institute, request.POST)
            if eform.is_valid():
                exam = eform.save(commit=False)
                exam.institute = institute
                exam.save()
                for subj in eform.cleaned_data.get('subjects', []):
                    ExamSubjectPaper.objects.get_or_create(
                        institute=institute,
                        exam=exam,
                        subject=subj,
                        defaults={'paper_date': exam.exam_date},
                    )
                messages.success(request, f'Exam "{exam.title}" ({exam.exam_code}) created! Now enter subject-wise marks.')
                return redirect('exam_detail', exam_id=exam.id)
            sform = SubjectForm(institute)
    else:
        eform = ExamForm(institute)
        sform = SubjectForm(institute)

    published_count = sum(1 for e in exams if e.status == 'published')
    total_results = ExamResult.objects.filter(institute=institute).count()
    passed_results = ExamResult.objects.filter(institute=institute, is_passed=True).count()
    pass_rate = round((passed_results / total_results) * 100) if total_results else None

    return render(
        request,
        'workspace/exams.html',
        {
            'exams': exams,
            'subjects': subjects,
            'exam_form': eform,
            'subject_form': sform,
            'metrics': {
                'total_exams': len(exams),
                'published_count': published_count,
                'subjects_count': len(subjects),
                'pass_rate': pass_rate,
            },
        },
    )


@module_required('exams')
def exam_detail(request, exam_id):
    institute = request.institute
    exam = get_object_or_404(
        Exam.objects.select_related('course', 'batch'),
        pk=exam_id,
        institute=institute,
    )
    papers = list(exam.papers.select_related('subject').prefetch_related('questions').all())
    students = list(exam.target_students())

    selected_paper_id = request.GET.get('paper') or request.POST.get('paper_id')
    active_tab = request.GET.get('tab') or request.POST.get('tab') or 'marks'
    if active_tab not in ('marks', 'questions', 'submissions', 'scoreboard'):
        active_tab = 'marks'

    active_paper = None
    if papers:
        active_paper = next((p for p in papers if str(p.id) == str(selected_paper_id)), papers[0])

    pform = ExamSubjectPaperForm(institute, exam, initial={'paper_date': max(exam.exam_date, timezone.localdate())})
    qform = ExamQuestionForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_paper':
            pform = ExamSubjectPaperForm(institute, exam, request.POST)
            if pform.is_valid():
                paper = pform.save(commit=False)
                paper.institute = institute
                paper.exam = exam
                paper.save()
                messages.success(request, f'Added "{paper.subject.name}" paper to {exam.title}.')
                return redirect(f'/app/exams/{exam.id}/?paper={paper.id}&tab=questions')
        elif action == 'add_question' and active_paper:
            active_tab = 'questions'
            qform = ExamQuestionForm(request.POST)
            if qform.is_valid():
                q = qform.save(commit=False)
                q.institute = institute
                q.paper = active_paper
                q.question_number = active_paper.questions.count() + 1
                q.save()
                active_paper.sync_marks_from_questions()
                messages.success(request, f'Added Q{q.question_number} to {active_paper.subject.name} Question Paper.')
                return redirect(f'/app/exams/{exam.id}/?paper={active_paper.id}&tab=questions')
        elif action == 'delete_question' and active_paper:
            q = get_object_or_404(ExamQuestion, pk=request.POST.get('question_id'), institute=institute, paper=active_paper)
            q.delete()
            for idx, rem in enumerate(active_paper.questions.order_by('question_number', 'id'), start=1):
                if rem.question_number != idx:
                    rem.question_number = idx
                    rem.save(update_fields=['question_number'])
            active_paper.sync_marks_from_questions()
            messages.info(request, 'Question removed from paper.')
            return redirect(f'/app/exams/{exam.id}/?paper={active_paper.id}&tab=questions')
        elif action == 'update_paper_meta' and active_paper:
            dur = request.POST.get('duration_minutes')
            inst_txt = (request.POST.get('instructions') or '').strip()
            raw_max = (request.POST.get('max_marks') or '').strip()
            raw_pass = (request.POST.get('passing_marks') or '').strip()
            if dur and dur.isdigit() and int(dur) > 0:
                active_paper.duration_minutes = int(dur)
            if raw_max:
                try:
                    mx = Decimal(raw_max)
                    if mx > 0:
                        active_paper.max_marks = mx
                except Exception:
                    pass
            if raw_pass:
                try:
                    pm = Decimal(raw_pass)
                    if pm >= 0:
                        active_paper.passing_marks = min(pm, active_paper.max_marks)
                except Exception:
                    pass
            active_paper.instructions = inst_txt
            active_paper.save(update_fields=['duration_minutes', 'max_marks', 'passing_marks', 'instructions'])
            messages.success(request, f'Updated {active_paper.subject.name} paper marks, timing & instructions.')
            return redirect(f'/app/exams/{exam.id}/?paper={active_paper.id}&tab=questions')
        elif action == 'toggle_online' and active_paper:
            active_paper.is_online_enabled = not active_paper.is_online_enabled
            active_paper.save(update_fields=['is_online_enabled'])
            messages.success(
                request,
                f'Online exam for {active_paper.subject.name} is now {"Enabled" if active_paper.is_online_enabled else "Paused"}.',
            )
            return redirect(f'/app/exams/{exam.id}/?paper={active_paper.id}&tab={active_tab}')
        elif action == 'grade_attempt' and active_paper:
            attempt = get_object_or_404(
                ExamAttempt, pk=request.POST.get('attempt_id'), institute=institute, paper=active_paper
            )
            for ans in attempt.answers.select_related('question').all():
                if not ans.question.is_objective():
                    raw_m = (request.POST.get(f'ans_marks_{ans.id}') or '').strip()
                    if raw_m != '':
                        try:
                            val = max(Decimal('0.00'), min(Decimal(raw_m), ans.question.marks))
                        except Exception:
                            val = Decimal('0.00')
                        ans.marks_awarded = val
                        ans.is_graded = True
                        ans.is_correct = val >= (ans.question.marks * Decimal('0.35'))
                        ans.save(update_fields=['marks_awarded', 'is_graded', 'is_correct'])
            attempt.recalculate_score_and_sync()
            messages.success(request, f'Updated online exam score for {attempt.student.full_name} ({attempt.total_score}).')
            return redirect(f'/app/exams/{exam.id}/?paper={active_paper.id}&tab=submissions')
        elif action == 'save_marks' and active_paper:
            saved = 0
            for stu in students:
                raw_marks = (request.POST.get(f'marks_{stu.id}') or '').strip()
                is_absent = request.POST.get(f'absent_{stu.id}') == 'on'
                remarks = (request.POST.get(f'remarks_{stu.id}') or '').strip()
                if not is_absent and raw_marks == '':
                    continue
                try:
                    marks_val = Decimal(raw_marks) if raw_marks != '' else Decimal('0.00')
                except Exception:
                    marks_val = Decimal('0.00')
                ExamResult.objects.update_or_create(
                    institute=institute,
                    exam=exam,
                    paper=active_paper,
                    student=stu,
                    defaults={
                        'marks_obtained': marks_val,
                        'is_absent': is_absent,
                        'remarks': remarks,
                    },
                )
                saved += 1
            if exam.status == 'scheduled' and saved > 0:
                exam.status = 'completed'
                exam.save(update_fields=['status'])
            messages.success(request, f'Saved {active_paper.subject.name} marks for {saved} student(s).')
            return redirect(f'/app/exams/{exam.id}/?paper={active_paper.id}&tab=marks')
        elif action == 'update_status':
            new_status = request.POST.get('status')
            if new_status in dict(Exam.STATUS_CHOICES):
                exam.status = new_status
                exam.save(update_fields=['status'])
                messages.success(request, f'Exam status updated to {exam.get_status_display()}.')
            return redirect(f'/app/exams/{exam.id}/?tab={active_tab}' + (f'&paper={active_paper.id}' if active_paper else ''))

    # Marks map for active paper
    paper_results = {}
    paper_questions = []
    paper_attempts = []
    if active_paper:
        paper_results = {
            r.student_id: r
            for r in ExamResult.objects.filter(institute=institute, paper=active_paper)
        }
        paper_questions = list(active_paper.questions.all())
        paper_attempts = list(
            ExamAttempt.objects.select_related('student')
            .prefetch_related('answers__question')
            .filter(institute=institute, paper=active_paper)
        )
    paper_attempts_by_student = {a.student_id: a for a in paper_attempts}
    marks_rows = [
        {
            'student': stu,
            'result': paper_results.get(stu.id),
            'attempt': paper_attempts_by_student.get(stu.id),
        }
        for stu in students
    ]

    # Consolidated student-wise scoreboard across ALL subject papers in this exam
    all_results = list(
        ExamResult.objects.select_related('paper__subject')
        .filter(institute=institute, exam=exam)
    )
    by_student = {}
    for res in all_results:
        by_student.setdefault(res.student_id, {})[res.paper_id] = res

    scoreboard = []
    for stu in students:
        stu_map = by_student.get(stu.id, {})
        total_obtained = sum((r.marks_obtained for r in stu_map.values()), Decimal('0.00'))
        total_max = sum((p.max_marks for p in papers if p.id in stu_map), Decimal('0.00'))
        pct = ((total_obtained / total_max) * Decimal('100')).quantize(Decimal('0.01')) if total_max else Decimal('0.00')
        all_passed = bool(stu_map) and all(r.is_passed for r in stu_map.values())
        scoreboard.append({
            'student': stu,
            'paper_cells': [stu_map.get(p.id) for p in papers],
            'total_obtained': total_obtained,
            'total_max': total_max,
            'percentage': pct,
            'grade': ExamResult.compute_grade(float(pct)) if total_max else '—',
            'all_passed': all_passed,
            'has_marks': bool(stu_map),
        })

    return render(
        request,
        'workspace/exam_detail.html',
        {
            'exam': exam,
            'papers': papers,
            'active_paper': active_paper,
            'active_tab': active_tab,
            'paper_questions': paper_questions,
            'paper_attempts': paper_attempts,
            'marks_rows': marks_rows,
            'scoreboard': scoreboard,
            'paper_form': pform,
            'question_form': qform,
            'status_choices': Exam.STATUS_CHOICES,
        },
    )


@module_required('exams')
def exam_question_paper_print(request, exam_id, paper_id):
    institute = request.institute
    exam = get_object_or_404(Exam.objects.select_related('course', 'batch'), pk=exam_id, institute=institute)
    paper = get_object_or_404(
        ExamSubjectPaper.objects.select_related('subject'),
        pk=paper_id,
        exam=exam,
        institute=institute,
    )
    questions = list(paper.questions.all())
    show_key = request.GET.get('key') == '1'
    return render(
        request,
        'workspace/exam_question_paper_print.html',
        {
            'exam': exam,
            'paper': paper,
            'questions': questions,
            'show_key': show_key,
        },
    )


@module_required('exams')
def exam_report_card(request, exam_id, student_id):
    institute = request.institute
    exam = get_object_or_404(Exam.objects.select_related('course', 'batch'), pk=exam_id, institute=institute)
    student = get_object_or_404(Student.objects.select_related('course', 'batch'), pk=student_id, institute=institute)
    papers = list(exam.papers.select_related('subject').all())
    res_map = {
        r.paper_id: r
        for r in ExamResult.objects.filter(institute=institute, exam=exam, student=student)
    }

    rows = []
    total_obtained = Decimal('0.00')
    total_max = Decimal('0.00')
    all_passed = True
    any_result = False
    for p in papers:
        res = res_map.get(p.id)
        rows.append({'paper': p, 'result': res})
        if res:
            any_result = True
            total_obtained += res.marks_obtained
            total_max += p.max_marks
            if not res.is_passed:
                all_passed = False

    pct = ((total_obtained / total_max) * Decimal('100')).quantize(Decimal('0.01')) if total_max else Decimal('0.00')
    overall_grade = ExamResult.compute_grade(float(pct)) if any_result and total_max else '—'

    return render(
        request,
        'workspace/exam_report_card.html',
        {
            'exam': exam,
            'student': student,
            'rows': rows,
            'total_obtained': total_obtained,
            'total_max': total_max,
            'percentage': pct,
            'overall_grade': overall_grade,
            'all_passed': all_passed and any_result,
            'any_result': any_result,
        },
    )
