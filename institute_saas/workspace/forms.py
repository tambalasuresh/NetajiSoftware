from django import forms
from django.utils import timezone
from workspace.models import (
    Batch,
    Course,
    CustomNeed,
    CustomNeedField,
    Exam,
    ExamQuestion,
    ExamSubjectPaper,
    Expense,
    ModuleSubField,
    SalaryPayout,
    StaffMember,
    Student,
    StudentFee,
    Subject,
)


class CourseForm(forms.ModelForm):
    code = forms.CharField(
        required=False,
        max_length=30,
        label='Course Code (Optional)',
        help_text='Leave blank to auto-generate from your institute name (e.g. ACA-001).',
        widget=forms.TextInput(attrs={'placeholder': 'Auto-generated from institute name'}),
    )

    class Meta:
        model = Course
        fields = ['name', 'code', 'duration_months', 'monthly_fee', 'admission_fee', 'description', 'is_active']


class BatchForm(forms.ModelForm):
    class Meta:
        model = Batch
        fields = ['course', 'name', 'schedule', 'capacity', 'is_active']

    def __init__(self, institute, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['course'].queryset = Course.objects.filter(institute=institute, is_active=True)


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            'full_name', 'phone', 'parent_name', 'parent_phone', 'email',
            'course', 'batch', 'admission_date', 'monthly_fee_override', 'status', 'notes',
        ]
        widgets = {
            'admission_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, institute, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today_str = timezone.localdate().isoformat()
        self.fields['course'].queryset = Course.objects.filter(institute=institute, is_active=True)
        self.fields['batch'].queryset = Batch.objects.filter(institute=institute, is_active=True)
        self.fields['admission_date'].widget.attrs['min'] = today_str

    def clean_admission_date(self):
        val = self.cleaned_data.get('admission_date')
        today = timezone.localdate()
        if val and val < today and not (self.instance.pk and val == self.instance.admission_date):
            raise forms.ValidationError('Past dates are not allowed. Please pick today or a future date.')
        return val


class StudentFeeForm(forms.ModelForm):
    class Meta:
        model = StudentFee
        fields = [
            'student', 'billing_month', 'fee_type', 'amount_due',
            'discount', 'amount_paid', 'payment_method', 'notes',
        ]
        widgets = {
            'billing_month': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, institute, *args, **kwargs):
        super().__init__(*args, **kwargs)
        month_start = timezone.localdate().replace(day=1).isoformat()
        self.fields['student'].queryset = Student.objects.filter(institute=institute).exclude(status='left')
        self.fields['billing_month'].widget.attrs['min'] = month_start

    def clean_billing_month(self):
        val = self.cleaned_data.get('billing_month')
        month_start = timezone.localdate().replace(day=1)
        if val and val < month_start:
            raise forms.ValidationError('Past billing months are not allowed.')
        return val


class StaffForm(forms.ModelForm):
    class Meta:
        model = StaffMember
        fields = ['full_name', 'role_title', 'phone', 'email', 'monthly_salary', 'joined_on', 'is_active']
        widgets = {
            'joined_on': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['joined_on'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_joined_on(self):
        val = self.cleaned_data.get('joined_on')
        today = timezone.localdate()
        if val and val < today and not (self.instance.pk and val == self.instance.joined_on):
            raise forms.ValidationError('Past dates are not allowed. Please pick today or a future date.')
        return val


class SalaryPayoutForm(forms.ModelForm):
    class Meta:
        model = SalaryPayout
        fields = ['staff', 'salary_month', 'base_salary', 'bonus', 'deduction', 'payment_method', 'notes']
        widgets = {
            'salary_month': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, institute, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['staff'].queryset = StaffMember.objects.filter(institute=institute, is_active=True)
        self.fields['salary_month'].widget.attrs['min'] = timezone.localdate().replace(day=1).isoformat()

    def clean_salary_month(self):
        val = self.cleaned_data.get('salary_month')
        month_start = timezone.localdate().replace(day=1)
        if val and val < month_start:
            raise forms.ValidationError('Past salary months are not allowed.')
        return val


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ['title', 'category', 'amount', 'expense_date', 'payment_method', 'notes']
        widgets = {
            'expense_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['expense_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_expense_date(self):
        val = self.cleaned_data.get('expense_date')
        today = timezone.localdate()
        if val and val < today:
            raise forms.ValidationError('Past dates are not allowed. Please pick today or a future date.')
        return val


class CustomNeedForm(forms.ModelForm):
    fields_list = forms.CharField(
        required=False,
        label='Initial Sub-Fields (comma-separated, optional)',
        help_text='You can also add/edit typed sub-fields visually right after creating.',
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Room No, Bed Capacity, Monthly Fee'}),
    )

    class Meta:
        model = CustomNeed
        fields = ['name', 'category', 'description', 'pin_to_top']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2}),
        }


class CustomNeedFieldForm(forms.ModelForm):
    class Meta:
        model = CustomNeedField
        fields = ['label', 'field_type', 'options_csv', 'is_required', 'display_order']
        widgets = {
            'label': forms.TextInput(attrs={'placeholder': 'e.g. Bus Route, Blood Group, Room Fee'}),
            'options_csv': forms.TextInput(attrs={'placeholder': 'Option 1, Option 2, Option 3 (for Dropdown)'}),
        }


class ModuleSubFieldForm(forms.ModelForm):
    class Meta:
        model = ModuleSubField
        fields = ['target_module', 'label', 'field_type', 'options_csv', 'is_required', 'display_order']
        widgets = {
            'label': forms.TextInput(attrs={'placeholder': 'e.g. Blood Group, Scholarship %, Branch'}),
            'options_csv': forms.TextInput(attrs={'placeholder': 'Option 1, Option 2, Option 3 (for Dropdown)'}),
        }


class SubjectForm(forms.ModelForm):
    code = forms.CharField(
        required=False,
        max_length=30,
        label='Subject Code (Optional)',
        widget=forms.TextInput(attrs={'placeholder': 'Auto-generated if blank'}),
    )

    class Meta:
        model = Subject
        fields = ['course', 'name', 'code', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Physics, Mathematics, Python'}),
        }

    def __init__(self, institute, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['course'].queryset = Course.objects.filter(institute=institute, is_active=True)
        self.fields['course'].required = False
        self.fields['course'].empty_label = 'All Courses (Institute-wide)'


class ExamForm(forms.ModelForm):
    subjects = forms.ModelMultipleChoiceField(
        queryset=Subject.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text='Select subjects to include in this exam (default 100 max / 35 pass; editable next).',
    )

    class Meta:
        model = Exam
        fields = ['title', 'course', 'batch', 'exam_date', 'remarks']
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Unit Test 1 - December'}),
            'exam_date': forms.DateInput(attrs={'type': 'date'}),
            'remarks': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Optional exam instructions'}),
        }

    def __init__(self, institute, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['course'].queryset = Course.objects.filter(institute=institute, is_active=True)
        self.fields['course'].required = False
        self.fields['course'].empty_label = 'All Courses'
        self.fields['batch'].queryset = Batch.objects.filter(institute=institute, is_active=True)
        self.fields['batch'].required = False
        self.fields['batch'].empty_label = 'All Batches'
        self.fields['subjects'].queryset = Subject.objects.filter(institute=institute, is_active=True)
        self.fields['exam_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_exam_date(self):
        val = self.cleaned_data.get('exam_date')
        today = timezone.localdate()
        if val and val < today and not (self.instance.pk and val == self.instance.exam_date):
            raise forms.ValidationError('Past dates are not allowed. Please pick today or a future date.')
        return val


class ExamSubjectPaperForm(forms.ModelForm):
    class Meta:
        model = ExamSubjectPaper
        fields = ['subject', 'paper_date', 'duration_minutes', 'max_marks', 'passing_marks', 'instructions']
        widgets = {
            'paper_date': forms.DateInput(attrs={'type': 'date'}),
            'instructions': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, institute, exam=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Subject.objects.filter(institute=institute, is_active=True)
        if exam:
            used_ids = exam.papers.values_list('subject_id', flat=True)
            qs = qs.exclude(id__in=used_ids)
        self.fields['subject'].queryset = qs
        self.fields['paper_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_paper_date(self):
        val = self.cleaned_data.get('paper_date')
        today = timezone.localdate()
        if val and val < today:
            raise forms.ValidationError('Past dates are not allowed. Please pick today or a future date.')
        return val

    def clean(self):
        cleaned = super().clean()
        mx = cleaned.get('max_marks')
        pm = cleaned.get('passing_marks')
        if mx is not None and pm is not None and pm > mx:
            self.add_error('passing_marks', 'Passing marks cannot exceed max marks.')
        return cleaned


class ExamQuestionForm(forms.ModelForm):
    class Meta:
        model = ExamQuestion
        fields = [
            'section_title', 'question_type', 'marks', 'question_text',
            'option_a', 'option_b', 'option_c', 'option_d', 'correct_answer',
        ]
        widgets = {
            'section_title': forms.TextInput(attrs={'placeholder': 'e.g. Section A - MCQs'}),
            'question_text': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Write the question here...'}),
            'option_a': forms.TextInput(attrs={'placeholder': 'Option A'}),
            'option_b': forms.TextInput(attrs={'placeholder': 'Option B'}),
            'option_c': forms.TextInput(attrs={'placeholder': 'Option C'}),
            'option_d': forms.TextInput(attrs={'placeholder': 'Option D'}),
            'correct_answer': forms.TextInput(attrs={'placeholder': 'Click A / B / C / D above or type key answer'}),
        }
