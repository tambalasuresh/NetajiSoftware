import re
from decimal import Decimal
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from billing.models import InstituteModuleConfig
from core.models import Institute
from workspace.models import ExamAnswer, ExamAttempt, ExamSubjectPaper, Student


def _digits_only(val):
    return re.sub(r'\D+', '', val or '')[-10:]


def _verified_student(request, institute):
    sid = request.session.get('online_exam_student_id')
    inst_id = request.session.get('online_exam_institute_id')
    if not sid or inst_id != institute.id:
        return None
    return Student.objects.select_related('course', 'batch').filter(
        pk=sid, institute=institute, status='active'
    ).first()


def _institute_online_exam_ready(institute):
    sub = getattr(institute, 'subscription', None)
    if not sub or not sub.is_valid():
        return False
    return InstituteModuleConfig.objects.filter(
        institute=institute, module__key='exams', is_enabled=True
    ).exists()


def online_exam_lookup(request):
    """Entry page when student visits /online-exam/ without an institute code."""
    if request.method == 'POST':
        inst_code = (request.POST.get('institute_code') or '').strip().upper()
        student_id = (request.POST.get('student_id') or '').strip()
        phone = (request.POST.get('phone') or '').strip()

        institute = Institute.objects.filter(code__iexact=inst_code, is_active=True).first()
        if not institute:
            messages.error(request, f'Institute code "{inst_code}" not found.')
            return render(request, 'online_exam/lookup.html')
        if not _institute_online_exam_ready(institute):
            messages.warning(request, f'{institute.name} does not have Online Exams active right now.')
            return render(request, 'online_exam/lookup.html')

        student = _match_student(institute, student_id, phone)
        if not student:
            messages.error(request, 'Student ID or registered phone number did not match.')
            return render(request, 'online_exam/lookup.html', {'prefill_code': inst_code})

        request.session['online_exam_student_id'] = student.id
        request.session['online_exam_institute_id'] = institute.id
        messages.success(request, f'Welcome {student.full_name}! Select an online exam below.')
        return redirect('online_exam_portal', institute_code=institute.code)

    return render(request, 'online_exam/lookup.html')


def _match_student(institute, student_id, phone):
    stu = Student.objects.select_related('course', 'batch').filter(
        institute=institute, student_id__iexact=student_id.strip(), status='active'
    ).first()
    if not stu:
        return None
    entered = _digits_only(phone)
    stored = _digits_only(stu.phone)
    stored_parent = _digits_only(stu.parent_phone)
    if not entered or (entered != stored and entered != stored_parent):
        return None
    return stu


def online_exam_portal(request, institute_code):
    """Institute-branded Student Online Exam Portal."""
    institute = get_object_or_404(Institute, code__iexact=institute_code, is_active=True)
    portal_active = _institute_online_exam_ready(institute)
    student = _verified_student(request, institute)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'logout_student':
            request.session.pop('online_exam_student_id', None)
            request.session.pop('online_exam_institute_id', None)
            messages.info(request, 'Signed out of student exam portal.')
            return redirect('online_exam_portal', institute_code=institute.code)
        elif action == 'verify_student':
            if not portal_active:
                messages.warning(request, 'Online exams are currently unavailable for this institute.')
                return redirect('online_exam_portal', institute_code=institute.code)
            sid_input = request.POST.get('student_id') or ''
            phone_input = request.POST.get('phone') or ''
            matched = _match_student(institute, sid_input, phone_input)
            if not matched:
                messages.error(request, 'Invalid Student ID or phone number for this institute.')
            else:
                request.session['online_exam_student_id'] = matched.id
                request.session['online_exam_institute_id'] = institute.id
                messages.success(request, f'Verified! Welcome {matched.full_name}.')
                return redirect('online_exam_portal', institute_code=institute.code)

    available_papers = []
    if student and portal_active:
        papers_qs = (
            ExamSubjectPaper.objects.select_related('exam', 'subject', 'exam__course', 'exam__batch')
            .prefetch_related('questions')
            .filter(institute=institute, is_online_enabled=True)
            .order_by('-exam__exam_date', 'subject__name')
        )
        attempts_by_paper = {
            a.paper_id: a
            for a in ExamAttempt.objects.filter(institute=institute, student=student)
        }
        for p in papers_qs:
            if not p.questions.exists():
                continue
            if p.exam.course_id and student.course_id != p.exam.course_id:
                continue
            if p.exam.batch_id and student.batch_id != p.exam.batch_id:
                continue
            available_papers.append({
                'paper': p,
                'question_count': p.questions.count(),
                'attempt': attempts_by_paper.get(p.id),
            })

    return render(
        request,
        'online_exam/portal.html',
        {
            'institute': institute,
            'portal_active': portal_active,
            'student': student,
            'available_papers': available_papers,
        },
    )


@transaction.atomic
def online_exam_attempt(request, institute_code, paper_id):
    """Distraction-free CBT Exam-Taking interface and auto-grading submission."""
    institute = get_object_or_404(Institute, code__iexact=institute_code, is_active=True)
    if not _institute_online_exam_ready(institute):
        messages.warning(request, 'Online exams are currently unavailable for this institute.')
        return redirect('online_exam_portal', institute_code=institute.code)

    student = _verified_student(request, institute)
    if not student:
        messages.info(request, 'Please verify your Student ID and phone number to start the exam.')
        return redirect('online_exam_portal', institute_code=institute.code)

    paper = get_object_or_404(
        ExamSubjectPaper.objects.select_related('exam', 'subject'),
        pk=paper_id,
        institute=institute,
        is_online_enabled=True,
    )
    if paper.exam.course_id and student.course_id != paper.exam.course_id:
        messages.error(request, 'This exam paper is assigned to another course.')
        return redirect('online_exam_portal', institute_code=institute.code)
    if paper.exam.batch_id and student.batch_id != paper.exam.batch_id:
        messages.error(request, 'This exam paper is assigned to another batch.')
        return redirect('online_exam_portal', institute_code=institute.code)

    existing_attempt = ExamAttempt.objects.filter(paper=paper, student=student).first()
    if existing_attempt:
        return redirect('online_exam_result', institute_code=institute.code, attempt_id=existing_attempt.id)

    questions = list(paper.questions.all())
    if not questions:
        messages.warning(request, 'This paper has no questions configured yet.')
        return redirect('online_exam_portal', institute_code=institute.code)

    session_key = f'exam_start_{paper.id}_{student.id}'
    if request.method == 'POST':
        start_ts = request.session.pop(session_key, None)
        now = timezone.now()
        if start_ts:
            try:
                started_dt = timezone.datetime.fromisoformat(start_ts)
                elapsed = max(int((now - started_dt).total_seconds()), 1)
            except ValueError:
                elapsed = 0
        else:
            elapsed = 0
        elapsed = min(elapsed, paper.duration_minutes * 60)

        attempt = ExamAttempt.objects.create(
            institute=institute,
            exam=paper.exam,
            paper=paper,
            student=student,
            started_at=now - timezone.timedelta(seconds=elapsed),
            time_taken_seconds=elapsed,
        )

        for q in questions:
            raw_ans = (request.POST.get(f'q_{q.id}') or '').strip()
            if q.is_objective():
                correct = q.check_answer(raw_ans)
                ExamAnswer.objects.create(
                    attempt=attempt,
                    question=q,
                    selected_answer=raw_ans,
                    is_correct=correct,
                    is_graded=True,
                    marks_awarded=q.marks if correct else Decimal('0.00'),
                )
            else:
                ExamAnswer.objects.create(
                    attempt=attempt,
                    question=q,
                    selected_answer=raw_ans,
                    is_correct=False,
                    is_graded=False,
                    marks_awarded=Decimal('0.00'),
                )

        attempt.recalculate_score_and_sync()
        messages.success(request, f'Exam submitted! Score recorded: {attempt.total_score} / {paper.max_marks}.')
        return redirect('online_exam_result', institute_code=institute.code, attempt_id=attempt.id)

    if session_key not in request.session:
        request.session[session_key] = timezone.now().isoformat()

    return render(
        request,
        'online_exam/take_exam.html',
        {
            'institute': institute,
            'student': student,
            'paper': paper,
            'exam': paper.exam,
            'questions': questions,
        },
    )


def online_exam_result(request, institute_code, attempt_id):
    """Instant student score summary and question-by-question feedback."""
    institute = get_object_or_404(Institute, code__iexact=institute_code, is_active=True)
    student = _verified_student(request, institute)
    if not student:
        return redirect('online_exam_portal', institute_code=institute.code)

    attempt = get_object_or_404(
        ExamAttempt.objects.select_related('exam', 'paper__subject', 'student'),
        pk=attempt_id,
        institute=institute,
        student=student,
    )
    answers = list(attempt.answers.select_related('question').all())
    correct_count = sum(1 for a in answers if a.question.is_objective() and a.is_correct)
    objective_count = sum(1 for a in answers if a.question.is_objective())
    question_total_marks = sum((a.question.marks for a in answers), Decimal('0.00'))
    display_max_marks = question_total_marks if question_total_marks > Decimal('0.00') else attempt.paper.max_marks
    pct = ((attempt.total_score / display_max_marks) * Decimal('100')).quantize(Decimal('0.01')) if display_max_marks else Decimal('0.00')

    answer_rows = []
    for a in answers:
        answer_rows.append({
            'obj': a,
            'selected_display': a.question.format_option_label(a.selected_answer),
            'correct_display': a.question.format_option_label(a.question.correct_answer),
        })

    return render(
        request,
        'online_exam/result.html',
        {
            'institute': institute,
            'student': student,
            'attempt': attempt,
            'answers': answers,
            'answer_rows': answer_rows,
            'correct_count': correct_count,
            'objective_count': objective_count,
            'display_max_marks': display_max_marks,
            'percentage': pct,
        },
    )
