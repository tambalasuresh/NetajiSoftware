from django.contrib import admin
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

for model in [Course, Batch, Student, StudentFee, StudentAttendance, StaffMember, SalaryPayout, Expense, CustomNeed, CustomNeedField, CustomNeedEntry, ModuleSubField, Subject, Exam, ExamSubjectPaper, ExamQuestion, ExamResult, ExamAttempt, ExamAnswer]:
    admin.site.register(model)
