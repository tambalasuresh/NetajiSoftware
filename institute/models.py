from datetime import date, datetime
from decimal import Decimal
from django.db import models
from django.db.models import Sum
from django.utils import timezone


class Course(models.Model):
    """Represents a course/program offered by the institute with fee plan defaults."""

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, unique=True)
    default_monthly_fee = models.DecimalField(max_digits=10, decimal_places=2)
    registration_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('500.00'))
    duration_months = models.PositiveIntegerField(default=6)
    schedule = models.CharField(max_length=120, blank=True, help_text='e.g. Mon-Sat • 09:00 AM - 11:00 AM')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self) -> str:
        return f'{self.name} ({self.code})'


class Staff(models.Model):
    """Represents institute faculty and administrative staff."""

    ROLE_CHOICES = [
        ('Faculty', 'Faculty'),
        ('Senior Trainer', 'Senior Trainer'),
        ('Coordinator', 'Coordinator'),
        ('Admin', 'Admin'),
        ('Accountant', 'Accountant'),
        ('Lab Assistant', 'Lab Assistant'),
    ]

    STATUS_ACTIVE = 'active'
    STATUS_ON_LEAVE = 'on_leave'
    STATUS_INACTIVE = 'inactive'
    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Active'),
        (STATUS_ON_LEAVE, 'On Leave'),
        (STATUS_INACTIVE, 'Inactive'),
    ]

    emp_code = models.CharField(max_length=30, unique=True, blank=True)
    full_name = models.CharField(max_length=120)
    role = models.CharField(max_length=40, choices=ROLE_CHOICES, default='Faculty')
    department = models.CharField(max_length=80, blank=True)
    assigned_subjects = models.CharField(max_length=200, blank=True, help_text='Comma-separated subjects taught')
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    monthly_salary = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    join_date = models.DateField(default=timezone.localdate)
    photo = models.FileField(upload_to='staff/photos/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['full_name']
        verbose_name_plural = 'Staff'

    def save(self, *args, **kwargs):
        if not self.emp_code:
            prefix = 'STF-'
            last = (
                Staff.objects.filter(emp_code__startswith=prefix)
                .order_by('-emp_code')
                .values_list('emp_code', flat=True)
                .first()
            )
            next_num = 1
            if last:
                try:
                    next_num = int(last.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    next_num = Staff.objects.count() + 1
            self.emp_code = f'{prefix}{next_num:03d}'
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f'{self.emp_code} - {self.full_name} ({self.role})'


class Batch(models.Model):
    """Represents a scheduled batch under a course, optionally assigned to an instructor."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='batches')
    name = models.CharField(max_length=100, help_text='e.g. Morning Batch A')
    timing = models.CharField(max_length=120, help_text='e.g. Mon-Sat • 09:00 AM - 11:00 AM')
    instructor = models.ForeignKey(
        Staff, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_batches'
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['course__name', 'name']
        verbose_name_plural = 'Batches'

    def __str__(self) -> str:
        return f'{self.course.code} - {self.name} ({self.timing})'


class Student(models.Model):
    """Represents a registered student enrolled in a course and batch."""

    STATUS_ACTIVE = 'active'
    STATUS_PENDING = 'pending'
    STATUS_LEFT = 'left'
    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Active'),
        (STATUS_PENDING, 'Pending'),
        (STATUS_LEFT, 'Left'),
    ]

    reg_no = models.CharField(max_length=30, unique=True, blank=True)
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    parent_name = models.CharField(max_length=120, blank=True)
    parent_phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name='students')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='students')
    batch_timing = models.CharField(max_length=120, blank=True)
    admission_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('500.00'))
    monthly_fee = models.DecimalField(max_digits=10, decimal_places=2)
    admission_date = models.DateField(default=timezone.localdate)
    address = models.TextField(blank=True)
    photo = models.FileField(upload_to='students/photos/', blank=True, null=True)
    document = models.FileField(upload_to='students/documents/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-admission_date', '-id']

    def save(self, *args, **kwargs):
        if not self.reg_no:
            year = (self.admission_date or timezone.localdate()).year
            prefix = f'NI-{year}-'
            last = (
                Student.objects.filter(reg_no__startswith=prefix)
                .order_by('-reg_no')
                .values_list('reg_no', flat=True)
                .first()
            )
            next_num = 1
            if last:
                try:
                    next_num = int(last.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    next_num = Student.objects.count() + 1
            self.reg_no = f'{prefix}{next_num:03d}'
        if self.batch_id and not self.batch_timing:
            self.batch_timing = self.batch.timing
        elif not self.batch_timing and self.course_id:
            self.batch_timing = self.course.schedule
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f'{self.reg_no} - {self.full_name}'


class StudentAttendance(models.Model):
    """Daily attendance entry for a student, including parent absence notification tracking."""

    STATUS_PRESENT = 'present'
    STATUS_ABSENT = 'absent'
    STATUS_LATE = 'late'
    STATUS_CHOICES = [
        (STATUS_PRESENT, 'Present'),
        (STATUS_ABSENT, 'Absent'),
        (STATUS_LATE, 'Late'),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='attendances')
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=STATUS_PRESENT)
    remarks = models.CharField(max_length=200, blank=True)
    parent_notified = models.BooleanField(default=False)
    notified_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['student', 'date'], name='unique_student_attendance_per_day'),
        ]
        ordering = ['-date', 'student__full_name']

    def __str__(self) -> str:
        return f'{self.student.full_name} - {self.date}: {self.status}'


class StaffAttendance(models.Model):
    """Daily attendance entry for a staff member."""

    STATUS_PRESENT = 'present'
    STATUS_ABSENT = 'absent'
    STATUS_HALF_DAY = 'half_day'
    STATUS_LEAVE = 'leave'
    STATUS_CHOICES = [
        (STATUS_PRESENT, 'Present'),
        (STATUS_ABSENT, 'Absent'),
        (STATUS_HALF_DAY, 'Half Day'),
        (STATUS_LEAVE, 'Leave'),
    ]

    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='attendances')
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=STATUS_PRESENT)
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    remarks = models.CharField(max_length=200, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['staff', 'date'], name='unique_staff_attendance_per_day'),
        ]
        ordering = ['-date', 'staff__full_name']

    def __str__(self) -> str:
        return f'{self.staff.full_name} - {self.date}: {self.status}'


class MonthlyFee(models.Model):
    """Fee ledger record for a student (Monthly Tuition or Admission/Registration Fee)."""

    TYPE_MONTHLY = 'monthly'
    TYPE_ADMISSION = 'admission'
    TYPE_CHOICES = [
        (TYPE_MONTHLY, 'Monthly Tuition'),
        (TYPE_ADMISSION, 'Admission / Registration'),
    ]

    STATUS_PENDING = 'pending'
    STATUS_PARTIAL = 'partial'
    STATUS_PAID = 'paid'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PARTIAL, 'Partial'),
        (STATUS_PAID, 'Paid'),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='monthly_fees')
    month = models.CharField(max_length=7, db_index=True, help_text='Format: YYYY-MM')
    fee_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_MONTHLY)
    total_fee = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    late_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    paid_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    due_date = models.DateField()
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=STATUS_PENDING)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    reminder_count = models.PositiveIntegerField(default=0)
    notes = models.CharField(max_length=200, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['student', 'month', 'fee_type'], name='unique_student_fee_per_month_type'),
        ]
        ordering = ['-month', 'fee_type', 'student__full_name']

    @property
    def net_payable(self) -> Decimal:
        net = (self.total_fee or Decimal('0.00')) + (self.late_fee or Decimal('0.00')) - (self.discount or Decimal('0.00'))
        return max(net, Decimal('0.00'))

    @property
    def balance_due(self) -> Decimal:
        bal = self.net_payable - (self.paid_amount or Decimal('0.00'))
        return max(bal, Decimal('0.00'))

    @property
    def month_label(self) -> str:
        try:
            dt = datetime.strptime(self.month, '%Y-%m')
            return dt.strftime('%B %Y')
        except ValueError:
            return self.month

    @property
    def is_overdue(self) -> bool:
        return self.status != self.STATUS_PAID and self.due_date < timezone.localdate()

    def recalculate(self, save: bool = True) -> None:
        total_paid = self.payments.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        self.paid_amount = total_paid
        net = self.net_payable
        if total_paid >= net and net >= Decimal('0.00'):
            self.status = self.STATUS_PAID
        elif total_paid > Decimal('0.00'):
            self.status = self.STATUS_PARTIAL
        else:
            self.status = self.STATUS_PENDING
        if save:
            self.save(update_fields=['paid_amount', 'status', 'updated_at'])

    def __str__(self) -> str:
        return f'{self.student.full_name} ({self.month} • {self.get_fee_type_display()}) - {self.status}'


class FeePayment(models.Model):
    """Individual payment transaction against a student's MonthlyFee record."""

    MODE_CHOICES = [
        ('Cash', 'Cash'),
        ('UPI', 'UPI'),
        ('Bank Transfer', 'Bank Transfer'),
        ('Card', 'Card'),
        ('Cheque', 'Cheque'),
    ]

    monthly_fee = models.ForeignKey(MonthlyFee, on_delete=models.CASCADE, related_name='payments')
    receipt_no = models.CharField(max_length=30, unique=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_mode = models.CharField(max_length=25, choices=MODE_CHOICES, default='Cash')
    paid_on = models.DateField(default=timezone.localdate)
    remarks = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-paid_on', '-id']

    def save(self, *args, **kwargs):
        if not self.receipt_no:
            ym = (self.monthly_fee.month or timezone.localdate().strftime('%Y-%m')).replace('-', '')
            prefix = f'RCP-{ym}-'
            last = (
                FeePayment.objects.filter(receipt_no__startswith=prefix)
                .order_by('-receipt_no')
                .values_list('receipt_no', flat=True)
                .first()
            )
            next_num = 1
            if last:
                try:
                    next_num = int(last.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    next_num = FeePayment.objects.count() + 1
            self.receipt_no = f'{prefix}{next_num:04d}'
        super().save(*args, **kwargs)
        self.monthly_fee.recalculate(save=True)

    def delete(self, *args, **kwargs):
        mf = self.monthly_fee
        super().delete(*args, **kwargs)
        mf.recalculate(save=True)

    def __str__(self) -> str:
        return f'{self.receipt_no} - ₹{self.amount}'


class SalaryAdvance(models.Model):
    """Salary advance issued to a staff member in a given month."""

    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='salary_advances')
    month = models.CharField(max_length=7, db_index=True, help_text='Format: YYYY-MM')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    advance_date = models.DateField(default=timezone.localdate)
    payment_mode = models.CharField(max_length=25, choices=FeePayment.MODE_CHOICES, default='Cash')
    remarks = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-advance_date', '-id']

    def __str__(self) -> str:
        return f'{self.staff.full_name} ({self.month}) Advance ₹{self.amount}'


class SalaryPayment(models.Model):
    """Monthly salary settlement and slip record for a staff member."""

    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='salary_payments')
    month = models.CharField(max_length=7, db_index=True, help_text='Format: YYYY-MM')
    slip_no = models.CharField(max_length=30, unique=True, blank=True)
    base_salary = models.DecimalField(max_digits=10, decimal_places=2)
    present_days = models.PositiveIntegerField(default=0)
    half_days = models.PositiveIntegerField(default=0)
    absent_days = models.PositiveIntegerField(default=0)
    deduction = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    advance_deducted = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    bonus = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    net_paid = models.DecimalField(max_digits=10, decimal_places=2)
    payment_mode = models.CharField(max_length=25, choices=FeePayment.MODE_CHOICES, default='Bank Transfer')
    paid_on = models.DateField(default=timezone.localdate)
    remarks = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['staff', 'month'], name='unique_salary_payment_per_month'),
        ]
        ordering = ['-month', 'staff__full_name']

    @property
    def month_label(self) -> str:
        try:
            dt = datetime.strptime(self.month, '%Y-%m')
            return dt.strftime('%B %Y')
        except ValueError:
            return self.month

    def save(self, *args, **kwargs):
        if not self.slip_no:
            ym = self.month.replace('-', '')
            prefix = f'SAL-{ym}-'
            last = (
                SalaryPayment.objects.filter(slip_no__startswith=prefix)
                .order_by('-slip_no')
                .values_list('slip_no', flat=True)
                .first()
            )
            next_num = 1
            if last:
                try:
                    next_num = int(last.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    next_num = SalaryPayment.objects.count() + 1
            self.slip_no = f'{prefix}{next_num:04d}'
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f'{self.slip_no} - {self.staff.full_name} ({self.month})'


class Expense(models.Model):
    """Institute operational expenses (Rent, Electricity, Internet, Other)."""

    CATEGORY_CHOICES = [
        ('Rent', 'Rent'),
        ('Electricity', 'Electricity'),
        ('Internet', 'Internet'),
        ('Stationery', 'Stationery & Print'),
        ('Maintenance', 'Maintenance'),
        ('Marketing', 'Marketing'),
        ('Other', 'Other Expenses'),
    ]

    title = models.CharField(max_length=140)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default='Other')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    expense_date = models.DateField(default=timezone.localdate, db_index=True)
    payment_mode = models.CharField(max_length=25, choices=FeePayment.MODE_CHOICES, default='Cash')
    paid_to = models.CharField(max_length=120, blank=True)
    notes = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-expense_date', '-id']

    def __str__(self) -> str:
        return f'{self.category}: {self.title} (₹{self.amount})'


def default_due_date_for_month(month_str: str) -> date:
    """Return the 10th day of the given YYYY-MM month as default fee due date."""
    try:
        dt = datetime.strptime(month_str, '%Y-%m')
        return date(dt.year, dt.month, 10)
    except ValueError:
        today = timezone.localdate()
        return date(today.year, today.month, 10)
