from decimal import Decimal
from django.db import models
from django.utils import timezone
from core.models import Institute


class Course(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='courses')
    name = models.CharField(max_length=140)
    code = models.CharField(max_length=30, blank=True)
    duration_months = models.PositiveIntegerField(default=6)
    monthly_fee = models.DecimalField(max_digits=10, decimal_places=2)
    admission_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    description = models.TextField(blank=True)
    extra_data = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('institute', 'code')
        ordering = ['name']

    @staticmethod
    def institute_prefix(institute):
        """Derive a clean uppercase code prefix from the institute's name."""
        words = [''.join(ch for ch in w if ch.isalnum()) for w in (institute.name or '').split()]
        words = [w for w in words if w]
        if len(words) >= 2:
            prefix = ''.join(w[0].upper() for w in words[:4])
        elif len(words) == 1:
            prefix = words[0][:3].upper()
        else:
            prefix = institute.code[:3].upper() or 'CRS'
        return prefix

    def save(self, *args, **kwargs):
        self.code = (self.code or '').strip().upper()
        if not self.code and self.institute_id:
            prefix = f'{self.institute_prefix(self.institute)}-'
            seq = Course.objects.filter(institute=self.institute, code__startswith=prefix).count() + 1
            while True:
                candidate = f'{prefix}{seq:03d}'
                if not Course.objects.filter(institute=self.institute, code=candidate).exclude(pk=self.pk).exists():
                    self.code = candidate
                    break
                seq += 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.name} ({self.code})'


class Batch(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='batches')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='batches')
    name = models.CharField(max_length=100)
    schedule = models.CharField(max_length=120, help_text='e.g. Mon-Sat 08:00 AM - 10:00 AM')
    capacity = models.PositiveIntegerField(default=40)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['course__name', 'name']

    def __str__(self):
        return f'{self.course.code} - {self.name}'


class Student(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('pending', 'Pending'),
        ('left', 'Left'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='students')
    student_id = models.CharField(max_length=30, editable=False)
    full_name = models.CharField(max_length=140)
    phone = models.CharField(max_length=20)
    parent_name = models.CharField(max_length=140, blank=True)
    parent_phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='students')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='students')
    admission_date = models.DateField(default=timezone.localdate)
    monthly_fee_override = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    notes = models.TextField(blank=True)
    extra_data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('institute', 'student_id')
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.student_id:
            yr = timezone.localdate().strftime('%Y')
            prefix = f'{self.institute.code}-{yr}-'
            seq = Student.objects.filter(institute=self.institute, student_id__startswith=prefix).count() + 1
            while True:
                candidate = f'{prefix}{seq:03d}'
                if not Student.objects.filter(institute=self.institute, student_id=candidate).exists():
                    self.student_id = candidate
                    break
                seq += 1
        super().save(*args, **kwargs)

    @property
    def effective_monthly_fee(self):
        if self.monthly_fee_override is not None:
            return self.monthly_fee_override
        if self.course:
            return self.course.monthly_fee
        return Decimal('0.00')

    def __str__(self):
        return f'{self.student_id} - {self.full_name}'


class StudentFee(models.Model):
    FEE_TYPES = [
        ('monthly', 'Monthly Tuition'),
        ('admission', 'Admission Fee'),
        ('exam', 'Exam / Material'),
        ('other', 'Other'),
    ]

    PAYMENT_METHODS = [
        ('cash', 'Cash'),
        ('upi', 'UPI'),
        ('bank_transfer', 'Bank Transfer'),
        ('card', 'Card'),
    ]

    PAYMENT_STATUS = [
        ('paid', 'Paid'),
        ('partial', 'Partial'),
        ('pending', 'Pending'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='student_fees')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='fees')
    receipt_no = models.CharField(max_length=35, editable=False)
    billing_month = models.DateField(default=timezone.localdate)
    fee_type = models.CharField(max_length=20, choices=FEE_TYPES, default='monthly')
    amount_due = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS, default='upi')
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS, default='pending')
    paid_on = models.DateField(null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('institute', 'receipt_no')
        ordering = ['-billing_month', '-created_at']

    def save(self, *args, **kwargs):
        net_due = max(self.amount_due - self.discount, Decimal('0.00'))
        if self.amount_paid >= net_due and net_due > 0:
            self.payment_status = 'paid'
            if not self.paid_on:
                self.paid_on = timezone.localdate()
        elif self.amount_paid > 0:
            self.payment_status = 'partial'
            if not self.paid_on:
                self.paid_on = timezone.localdate()
        else:
            self.payment_status = 'pending'
        if not self.receipt_no:
            ym = timezone.localdate().strftime('%Y%m')
            prefix = f'RCP-{self.institute.code}-{ym}-'
            seq = StudentFee.objects.filter(institute=self.institute, receipt_no__startswith=prefix).count() + 1
            while True:
                candidate = f'{prefix}{seq:04d}'
                if not StudentFee.objects.filter(institute=self.institute, receipt_no=candidate).exists():
                    self.receipt_no = candidate
                    break
                seq += 1
        super().save(*args, **kwargs)

    @property
    def balance_due(self):
        return max(self.amount_due - self.discount - self.amount_paid, Decimal('0.00'))

    def __str__(self):
        return f'{self.receipt_no} - {self.student.full_name}'


class StudentAttendance(models.Model):
    STATUS_CHOICES = [
        ('present', 'Present'),
        ('absent', 'Absent'),
        ('late', 'Late'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='attendance_records')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='attendance_records')
    date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='present')
    remarks = models.CharField(max_length=150, blank=True)

    class Meta:
        unique_together = ('institute', 'student', 'date')
        ordering = ['-date', 'student__full_name']

    def __str__(self):
        return f'{self.student.student_id} {self.date}: {self.status}'


class StaffMember(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='staff_members')
    staff_id = models.CharField(max_length=30, editable=False)
    full_name = models.CharField(max_length=140)
    role_title = models.CharField(max_length=100, default='Faculty')
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    monthly_salary = models.DecimalField(max_digits=10, decimal_places=2)
    joined_on = models.DateField(default=timezone.localdate)
    extra_data = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('institute', 'staff_id')
        ordering = ['full_name']

    def save(self, *args, **kwargs):
        if not self.staff_id:
            prefix = f'{self.institute.code}-STF-'
            seq = StaffMember.objects.filter(institute=self.institute, staff_id__startswith=prefix).count() + 1
            while True:
                candidate = f'{prefix}{seq:03d}'
                if not StaffMember.objects.filter(institute=self.institute, staff_id=candidate).exists():
                    self.staff_id = candidate
                    break
                seq += 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.staff_id} - {self.full_name}'


class SalaryPayout(models.Model):
    PAYMENT_METHODS = [
        ('bank_transfer', 'Bank Transfer'),
        ('upi', 'UPI'),
        ('cash', 'Cash'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='salary_payouts')
    staff = models.ForeignKey(StaffMember, on_delete=models.CASCADE, related_name='salary_payouts')
    slip_no = models.CharField(max_length=35, editable=False)
    salary_month = models.DateField(default=timezone.localdate)
    base_salary = models.DecimalField(max_digits=10, decimal_places=2)
    bonus = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    deduction = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    net_paid = models.DecimalField(max_digits=10, decimal_places=2)
    paid_on = models.DateField(default=timezone.localdate)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS, default='bank_transfer')
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        unique_together = ('institute', 'slip_no')
        ordering = ['-paid_on']

    def save(self, *args, **kwargs):
        self.net_paid = max(self.base_salary + self.bonus - self.deduction, Decimal('0.00'))
        if not self.slip_no:
            ym = timezone.localdate().strftime('%Y%m')
            prefix = f'SAL-{self.institute.code}-{ym}-'
            seq = SalaryPayout.objects.filter(institute=self.institute, slip_no__startswith=prefix).count() + 1
            while True:
                candidate = f'{prefix}{seq:04d}'
                if not SalaryPayout.objects.filter(institute=self.institute, slip_no=candidate).exists():
                    self.slip_no = candidate
                    break
                seq += 1
        super().save(*args, **kwargs)


class Expense(models.Model):
    CATEGORIES = [
        ('rent', 'Rent & Campus'),
        ('utilities', 'Electricity & Internet'),
        ('marketing', 'Marketing & Ads'),
        ('stationery', 'Books & Stationery'),
        ('maintenance', 'Maintenance'),
        ('other', 'Other'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='expenses')
    title = models.CharField(max_length=150)
    category = models.CharField(max_length=30, choices=CATEGORIES, default='other')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    expense_date = models.DateField(default=timezone.localdate)
    payment_method = models.CharField(max_length=30, default='upi')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-expense_date', '-created_at']

    def __str__(self):
        return f'{self.title} (₹{self.amount})'


class CustomNeed(models.Model):
    """Dynamic main top module/tracker that each institute creates for its unique needs."""

    CATEGORIES = [
        ('academics', 'Academics & Exams'),
        ('facilities', 'Hostel & Campus Facilities'),
        ('transport', 'Transport & Routes'),
        ('inventory', 'Library & Inventory'),
        ('communication', 'Parent / Student Requests'),
        ('other', 'Custom Requirement'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='custom_needs')
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=30, choices=CATEGORIES, default='other')
    description = models.TextField(blank=True)
    field_schema = models.JSONField(default=list, blank=True)
    pin_to_top = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def get_subfields(self):
        """Return relational CustomNeedField rows, seeding from legacy field_schema if needed."""
        fields = list(self.fields.order_by('display_order', 'id'))
        if not fields and self.field_schema:
            for idx, item in enumerate(self.field_schema):
                key = item.get('key') or f'field_{idx+1}'
                ftype = item.get('type') or 'text'
                if ftype not in dict(SUBFIELD_TYPES):
                    ftype = 'text'
                CustomNeedField.objects.get_or_create(
                    need=self,
                    key=key,
                    defaults={
                        'institute': self.institute,
                        'label': item.get('label') or key.replace('_', ' ').title(),
                        'field_type': ftype,
                        'options_csv': ','.join(item.get('options', [])),
                        'display_order': idx + 1,
                    },
                )
            fields = list(self.fields.order_by('display_order', 'id'))
        return fields

    def sync_schema_from_fields(self):
        self.field_schema = [
            {
                'key': f.key,
                'label': f.label,
                'type': f.field_type,
                'options': f.options_list(),
                'required': f.is_required,
            }
            for f in self.fields.order_by('display_order', 'id')
        ]
        self.save(update_fields=['field_schema'])

    def __str__(self):
        return f'{self.institute.code}: {self.name}'


SUBFIELD_TYPES = [
    ('text', 'Text'),
    ('number', 'Number / Amount'),
    ('date', 'Date'),
    ('select', 'Dropdown Options'),
    ('boolean', 'Yes / No'),
    ('phone', 'Phone Number'),
    ('email', 'Email Address'),
]


class CustomNeedField(models.Model):
    """Structured sub-fields inside a Main Custom Need."""

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='custom_need_fields')
    need = models.ForeignKey(CustomNeed, on_delete=models.CASCADE, related_name='fields')
    label = models.CharField(max_length=100)
    key = models.SlugField(max_length=80)
    field_type = models.CharField(max_length=20, choices=SUBFIELD_TYPES, default='text')
    options_csv = models.CharField(max_length=400, blank=True, help_text='Comma-separated choices for Dropdown type')
    is_required = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('need', 'key')
        ordering = ['display_order', 'id']

    def options_list(self):
        return [opt.strip() for opt in (self.options_csv or '').split(',') if opt.strip()]

    def __str__(self):
        return f'{self.need.name} -> {self.label} ({self.field_type})'


class ModuleSubField(models.Model):
    """Custom sub-fields attached by an institute to Core Modules (Students, Courses, Staff)."""

    TARGET_MODULES = [
        ('students', 'Students'),
        ('courses', 'Courses & Batches'),
        ('staff', 'Staff & Payroll'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='module_subfields')
    target_module = models.CharField(max_length=30, choices=TARGET_MODULES)
    label = models.CharField(max_length=100)
    key = models.SlugField(max_length=80)
    field_type = models.CharField(max_length=20, choices=SUBFIELD_TYPES, default='text')
    options_csv = models.CharField(max_length=400, blank=True)
    is_required = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('institute', 'target_module', 'key')
        ordering = ['target_module', 'display_order', 'id']

    def options_list(self):
        return [opt.strip() for opt in (self.options_csv or '').split(',') if opt.strip()]

    def __str__(self):
        return f'{self.institute.code} [{self.target_module}] -> {self.label}'


class CustomNeedEntry(models.Model):
    """Individual records added by an institute inside one of its CustomNeeds."""

    STATUS_CHOICES = [
        ('active', 'Active'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('closed', 'Closed'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='custom_need_entries')
    need = models.ForeignKey(CustomNeed, on_delete=models.CASCADE, related_name='entries')
    title = models.CharField(max_length=180)
    data = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.need.name}: {self.title}'


class Subject(models.Model):
    """Subject taught within an institute (optionally linked to a Course)."""

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='subjects')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='subjects')
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('institute', 'name', 'course')
        ordering = ['name']

    def save(self, *args, **kwargs):
        self.code = (self.code or '').strip().upper()
        if not self.code and self.institute_id:
            prefix = f'{Course.institute_prefix(self.institute)}-SUB-'
            seq = Subject.objects.filter(institute=self.institute, code__startswith=prefix).count() + 1
            while True:
                candidate = f'{prefix}{seq:03d}'
                if not Subject.objects.filter(institute=self.institute, code=candidate).exclude(pk=self.pk).exists():
                    self.code = candidate
                    break
                seq += 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.name} ({self.code})' if self.code else self.name


class Exam(models.Model):
    """An exam conducted by an institute across one or more subjects."""

    STATUS_CHOICES = [
        ('scheduled', 'Scheduled'),
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
        ('published', 'Results Published'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='exams')
    exam_code = models.CharField(max_length=30, editable=False)
    title = models.CharField(max_length=160)
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='exams')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='exams')
    exam_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled')
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('institute', 'exam_code')
        ordering = ['-exam_date', '-created_at']

    def save(self, *args, **kwargs):
        if not self.exam_code and self.institute_id:
            prefix = f'{Course.institute_prefix(self.institute)}-EXM-'
            seq = Exam.objects.filter(institute=self.institute, exam_code__startswith=prefix).count() + 1
            while True:
                candidate = f'{prefix}{seq:03d}'
                if not Exam.objects.filter(institute=self.institute, exam_code=candidate).exclude(pk=self.pk).exists():
                    self.exam_code = candidate
                    break
                seq += 1
        super().save(*args, **kwargs)

    def target_students(self):
        qs = Student.objects.select_related('course', 'batch').filter(institute=self.institute, status='active')
        if self.batch_id:
            qs = qs.filter(batch_id=self.batch_id)
        elif self.course_id:
            qs = qs.filter(course_id=self.course_id)
        return qs.order_by('full_name')

    def __str__(self):
        return f'{self.exam_code} - {self.title}'


class ExamSubjectPaper(models.Model):
    """A specific subject paper inside an Exam with max & passing marks."""

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='exam_papers')
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='papers')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='exam_papers')
    paper_date = models.DateField(default=timezone.localdate)
    duration_minutes = models.PositiveIntegerField(default=60)
    max_marks = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('100.00'))
    passing_marks = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('35.00'))
    instructions = models.TextField(blank=True, default='Read all questions carefully before answering.')
    is_online_enabled = models.BooleanField(default=True)

    class Meta:
        unique_together = ('exam', 'subject')
        ordering = ['paper_date', 'subject__name']

    @property
    def question_total_marks(self):
        return sum((q.marks for q in self.questions.all()), Decimal('0.00'))

    def sync_marks_from_questions(self):
        """Align paper max_marks & proportional passing_marks with Question Paper total when questions exist."""
        qtotal = self.question_total_marks
        if qtotal <= Decimal('0.00') or self.max_marks == qtotal:
            return False
        pass_ratio = (self.passing_marks / self.max_marks) if self.max_marks > Decimal('0.00') else Decimal('0.35')
        self.max_marks = qtotal
        self.passing_marks = (qtotal * pass_ratio).quantize(Decimal('0.01'))
        self.save(update_fields=['max_marks', 'passing_marks'])
        # Refresh any existing ExamResult grade/pass flags for this paper
        for res in self.results.all():
            res.save()
        return True

    def __str__(self):
        return f'{self.exam.title} - {self.subject.name}'


class ExamQuestion(models.Model):
    """Individual question inside an ExamSubjectPaper's Question Paper."""

    QUESTION_TYPES = [
        ('mcq', 'Multiple Choice (MCQ)'),
        ('short', 'Short Answer'),
        ('long', 'Long / Descriptive'),
        ('true_false', 'True / False'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='exam_questions')
    paper = models.ForeignKey(ExamSubjectPaper, on_delete=models.CASCADE, related_name='questions')
    question_number = models.PositiveIntegerField(default=1)
    section_title = models.CharField(max_length=80, blank=True, default='Section A')
    question_type = models.CharField(max_length=20, choices=QUESTION_TYPES, default='mcq')
    question_text = models.TextField()
    option_a = models.CharField(max_length=255, blank=True)
    option_b = models.CharField(max_length=255, blank=True)
    option_c = models.CharField(max_length=255, blank=True)
    option_d = models.CharField(max_length=255, blank=True)
    correct_answer = models.CharField(max_length=120, blank=True)
    marks = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('5.00'))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['question_number', 'id']

    def is_objective(self):
        return self.question_type in ('mcq', 'true_false')

    @staticmethod
    def _extract_option_letter(raw_text):
        """Parse option letter A-D from formats like 'A', 'A) 10', '(A)', 'Option A', 'opt c'."""
        import re
        s = (raw_text or '').strip().lower()
        if not s:
            return None
        if s in ('a', 'b', 'c', 'd'):
            return s
        m = re.match(r'^(?:option|opt|answer|ans)?\s*[:\-]?\s*\(?([a-d])\)?(?:\s*[\)\.\:\-\s]|$)', s)
        if m:
            return m.group(1)
        return None

    def format_option_label(self, raw_value):
        """Return clean display like 'A (10)' when an MCQ option letter maps to option text."""
        val = (raw_value or '').strip()
        if not val or self.question_type != 'mcq':
            return val
        letter = self._extract_option_letter(val)
        if not letter:
            return val
        opt_map = {
            'a': (self.option_a or '').strip(),
            'b': (self.option_b or '').strip(),
            'c': (self.option_c or '').strip(),
            'd': (self.option_d or '').strip(),
        }
        opt_text = opt_map.get(letter, '')
        return f'Option {letter.upper()} ({opt_text})' if opt_text else f'Option {letter.upper()}'

    def check_answer(self, raw_answer):
        """Return True/False for objective questions by matching option letter, 'Option A', or exact text."""
        ans = (raw_answer or '').strip().lower()
        key = (self.correct_answer or '').strip().lower()
        if not ans or not key:
            return False
        if ans == key:
            return True
        if self.question_type == 'true_false':
            true_set = {'true', 't', 'yes', '1'}
            false_set = {'false', 'f', 'no', '0'}
            if ans in true_set and key in true_set:
                return True
            if ans in false_set and key in false_set:
                return True
        if self.question_type == 'mcq':
            opt_map = {
                'a': (self.option_a or '').strip().lower(),
                'b': (self.option_b or '').strip().lower(),
                'c': (self.option_c or '').strip().lower(),
                'd': (self.option_d or '').strip().lower(),
            }
            ans_letter = self._extract_option_letter(ans)
            key_letter = self._extract_option_letter(key)
            if ans_letter and key_letter and ans_letter == key_letter:
                return True
            if ans_letter and opt_map.get(ans_letter) and opt_map[ans_letter] == key:
                return True
            if key_letter and opt_map.get(key_letter) and ans == opt_map[key_letter]:
                return True
        return False

    def __str__(self):
        return f'Q{self.question_number} ({self.paper.subject.name})'


class ExamResult(models.Model):
    """Subject-wise marks scored by a student for an ExamSubjectPaper."""

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='exam_results')
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='results')
    paper = models.ForeignKey(ExamSubjectPaper, on_delete=models.CASCADE, related_name='results')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='exam_results')
    marks_obtained = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('0.00'))
    is_absent = models.BooleanField(default=False)
    grade = models.CharField(max_length=5, blank=True)
    is_passed = models.BooleanField(default=False)
    remarks = models.CharField(max_length=150, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('paper', 'student')
        ordering = ['student__full_name']

    @staticmethod
    def compute_grade(pct):
        if pct >= 90:
            return 'A+'
        if pct >= 80:
            return 'A'
        if pct >= 70:
            return 'B+'
        if pct >= 60:
            return 'B'
        if pct >= 50:
            return 'C'
        if pct >= 35:
            return 'D'
        return 'F'

    @property
    def percentage(self):
        if self.is_absent or not self.paper.max_marks:
            return Decimal('0.00')
        return ((self.marks_obtained / self.paper.max_marks) * Decimal('100')).quantize(Decimal('0.01'))

    def save(self, *args, **kwargs):
        if self.is_absent:
            self.marks_obtained = Decimal('0.00')
            self.grade = 'AB'
            self.is_passed = False
        else:
            if self.marks_obtained > self.paper.max_marks:
                self.marks_obtained = self.paper.max_marks
            if self.marks_obtained < Decimal('0.00'):
                self.marks_obtained = Decimal('0.00')
            self.is_passed = self.marks_obtained >= self.paper.passing_marks
            self.grade = self.compute_grade(float(self.percentage))
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.student.student_id} - {self.paper.subject.name}: {self.marks_obtained}'


class ExamAttempt(models.Model):
    """A student's online exam session and submission for an ExamSubjectPaper."""

    STATUS_CHOICES = [
        ('submitted', 'Submitted (Pending Review)'),
        ('evaluated', 'Evaluated'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='exam_attempts')
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='attempts')
    paper = models.ForeignKey(ExamSubjectPaper, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='exam_attempts')
    started_at = models.DateTimeField(default=timezone.now)
    submitted_at = models.DateTimeField(auto_now_add=True)
    time_taken_seconds = models.PositiveIntegerField(default=0)
    auto_score = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('0.00'))
    total_score = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='evaluated')

    class Meta:
        unique_together = ('paper', 'student')
        ordering = ['-submitted_at']

    def recalculate_score_and_sync(self):
        self.paper.sync_marks_from_questions()
        self.paper.refresh_from_db()
        answers = list(self.answers.select_related('question').all())
        auto_pts = sum((a.marks_awarded for a in answers if a.question.is_objective()), Decimal('0.00'))
        total_pts = sum((a.marks_awarded for a in answers), Decimal('0.00'))
        has_unreviewed_desc = any((not a.question.is_objective() and not a.is_graded) for a in answers)
        self.auto_score = auto_pts
        self.total_score = min(total_pts, self.paper.max_marks)
        self.status = 'submitted' if has_unreviewed_desc else 'evaluated'
        self.save(update_fields=['auto_score', 'total_score', 'status'])

        ExamResult.objects.update_or_create(
            institute=self.institute,
            exam=self.exam,
            paper=self.paper,
            student=self.student,
            defaults={
                'marks_obtained': self.total_score,
                'is_absent': False,
                'remarks': 'Online Exam Submission',
            },
        )

    @property
    def time_taken_display(self):
        mins, secs = divmod(self.time_taken_seconds, 60)
        return f'{mins}m {secs:02d}s'

    def __str__(self):
        return f'{self.student.student_id} - {self.paper.subject.name} ({self.total_score})'


class ExamAnswer(models.Model):
    """Per-question response submitted by a student during an online ExamAttempt."""

    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(ExamQuestion, on_delete=models.CASCADE, related_name='student_answers')
    selected_answer = models.TextField(blank=True)
    is_correct = models.BooleanField(default=False)
    is_graded = models.BooleanField(default=True)
    marks_awarded = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))

    class Meta:
        unique_together = ('attempt', 'question')
        ordering = ['question__question_number']

    def __str__(self):
        return f'{self.attempt.student.student_id} Q{self.question.question_number}'
