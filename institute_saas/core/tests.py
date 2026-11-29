import tempfile
from datetime import timedelta
from decimal import Decimal
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from billing.models import InstituteSubscription, SubscriptionInvoice, SubscriptionPlan
from billing.services import ensure_catalog_seeded, sync_institute_modules
from core.models import Institute, InstituteMembership, User
from workspace.models import Course, CustomNeed, CustomNeedEntry, CustomNeedField, Exam, ExamAnswer, ExamAttempt, ExamQuestion, ExamResult, ExamSubjectPaper, ModuleSubField, Student, Subject


class SaaSPlatformFlowTests(TestCase):
    def setUp(self):
        ensure_catalog_seeded()

    def _create_institute(self, email, name, plan_slug='starter', status='trial'):
        user = User.objects.create_user(username=email.split('@')[0], email=email, password='secret123', first_name='Owner')
        inst = Institute.objects.create(
            name=name, institute_type='coaching', owner=user,
            email=email, phone='9999999999', city='Delhi', onboarding_completed=True,
        )
        InstituteMembership.objects.create(institute=inst, user=user, role='owner')
        plan = SubscriptionPlan.objects.get(slug=plan_slug)
        sub = InstituteSubscription.objects.create(
            institute=inst,
            plan=plan,
            status=status,
            trial_ends_at=timezone.now() + timedelta(days=14) if status == 'trial' else None,
            current_period_start=timezone.now() if status == 'active' else None,
            current_period_end=timezone.now() + timedelta(days=30) if status == 'active' else None,
        )
        sync_institute_modules(inst, plan.included_keys())
        return user, inst, sub

    def test_full_registration_onboarding_and_custom_need_flow(self):
        # 1. Register institute
        resp = self.client.post(reverse('register_institute'), {
            'institute_name': 'Vision Tech Institute',
            'institute_type': 'training',
            'city': 'Bengaluru',
            'owner_name': 'Kiran Rao',
            'email': 'kiran@visiontech.in',
            'phone': '9876543210',
            'password': 'password123',
            'plan_slug': 'starter',
        })
        self.assertRedirects(resp, reverse('onboarding_needs'))

        inst = Institute.objects.get(email='kiran@visiontech.in')
        self.assertFalse(inst.onboarding_completed)
        self.assertEqual(inst.subscription.effective_status(), 'trial')

        # 2. Onboarding: pick modules + custom need template + bespoke custom need
        resp = self.client.post(reverse('onboarding_needs'), {
            'plan_slug': 'growth',
            'modules': ['courses', 'students', 'fees', 'attendance', 'custom_needs'],
            'custom_templates': ['transport'],
            'custom_need_name': 'Laptop Inventory',
            'custom_need_category': 'inventory',
            'custom_need_fields': 'Serial No, Assigned To, Condition',
        })
        self.assertRedirects(resp, reverse('onboarding_activate'))
        inst.refresh_from_db()
        self.assertTrue(inst.onboarding_completed)
        self.assertEqual(inst.subscription.plan.slug, 'growth')
        self.assertEqual(inst.custom_needs.count(), 2)

        # 3. Activate Free Trial -> enter dashboard
        resp = self.client.post(reverse('onboarding_activate'), {'action': 'start_trial'})
        self.assertRedirects(resp, reverse('workspace_dashboard'))

    def test_monthly_subscription_checkout_and_invoice(self):
        user, inst, sub = self._create_institute('pay@inst.com', 'Pay Test Inst', plan_slug='starter', status='trial')
        self.client.force_login(user)

        resp = self.client.post(reverse('billing_checkout'), {
            'plan_slug': 'growth',
            'confirm_checkout': '1',
            'payment_method': 'upi',
            'transaction_ref': 'UPI12345',
        })
        inv = SubscriptionInvoice.objects.get(institute=inst)
        self.assertRedirects(resp, reverse('invoice_detail', args=[inv.id]))
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'active')
        self.assertEqual(sub.plan.slug, 'growth')
        self.assertEqual(inv.payment_status, 'paid')

    def test_bank_transfer_pending_and_platform_admin_approval(self):
        user, inst, sub = self._create_institute('bank@inst.com', 'Bank Inst', plan_slug='starter', status='trial')
        self.client.force_login(user)
        self.client.post(reverse('billing_checkout'), {
            'plan_slug': 'enterprise',
            'confirm_checkout': '1',
            'payment_method': 'bank_transfer',
            'transaction_ref': 'NEFT9988',
        })
        inv = SubscriptionInvoice.objects.get(institute=inst)
        self.assertEqual(inv.payment_status, 'pending')
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'trial')  # Not active until platform admin approves

        admin = User.objects.create_user(
            username='opadmin', email='op@edupulse.in', password='pw', is_platform_admin=True
        )
        self.client.force_login(admin)
        resp = self.client.post(reverse('platform_invoice_action', args=[inv.id]), {'decision': 'approve'})
        self.assertRedirects(resp, reverse('platform_dashboard'))
        inv.refresh_from_db()
        sub.refresh_from_db()
        self.assertEqual(inv.payment_status, 'paid')
        self.assertEqual(sub.status, 'active')
        self.assertEqual(sub.plan.slug, 'enterprise')

    def test_tenant_isolation_between_institutes(self):
        u1, inst1, _ = self._create_institute('a@inst.com', 'Institute A')
        u2, inst2, _ = self._create_institute('b@inst.com', 'Institute B')

        c1 = Course.objects.create(institute=inst1, name='Course A', code='CA', monthly_fee=Decimal('1000'))
        stu_a = Student.objects.create(institute=inst1, full_name='Secret Student A', phone='1111111111', course=c1)
        need_a = CustomNeed.objects.create(institute=inst1, name='Hostel A', field_schema=[{'key': 'room', 'label': 'Room', 'type': 'text'}])
        CustomNeedEntry.objects.create(institute=inst1, need=need_a, title='Room 101', data={'room': '101'})

        # Login as Institute B
        self.client.force_login(u2)
        resp = self.client.get(reverse('students_list'))
        self.assertNotContains(resp, 'Secret Student A')

        # Attempting direct access to Institute A's student or custom need returns 404
        resp_stu = self.client.get(reverse('student_detail', args=[stu_a.id]))
        self.assertEqual(resp_stu.status_code, 404)
        resp_need = self.client.get(reverse('custom_need_detail', args=[need_a.id]))
        self.assertEqual(resp_need.status_code, 404)

    def test_module_gating_and_expired_subscription_lock(self):
        user, inst, sub = self._create_institute('gate@inst.com', 'Gate Inst', plan_slug='starter', status='trial')
        self.client.force_login(user)

        # 'attendance' is disabled on Starter by default -> redirects to manage_needs
        resp = self.client.get(reverse('attendance_view'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/app/needs/', resp.url)

        # Expire trial -> workspace dashboard redirects to billing
        sub.trial_ends_at = timezone.now() - timedelta(days=1)
        sub.save()
        resp = self.client.get(reverse('workspace_dashboard'))
        self.assertRedirects(resp, reverse('billing_overview'))

    def test_role_permissions_for_teacher(self):
        _, inst, _ = self._create_institute('owner@inst.com', 'Role Inst', plan_slug='growth', status='active')
        teacher = User.objects.create_user(username='teach', email='teach@inst.com', password='pw')
        InstituteMembership.objects.create(institute=inst, user=teacher, role='teacher')
        self.client.force_login(teacher)

        # Teacher can open workspace dashboard, but cannot open billing checkout
        resp_dash = self.client.get(reverse('workspace_dashboard'))
        self.assertEqual(resp_dash.status_code, 200)
        resp_checkout = self.client.get(reverse('billing_checkout'))
        self.assertRedirects(resp_checkout, reverse('workspace_dashboard'))

    def test_main_top_need_and_subfields_builder(self):
        user, inst, _ = self._create_institute('subf@inst.com', 'SubField Inst', plan_slug='growth', status='active')
        self.client.force_login(user)

        # Create a Main Need
        resp = self.client.post(reverse('custom_needs_list'), {
            'name': 'Transport Routes',
            'category': 'transport',
            'description': 'Manage school buses',
            'pin_to_top': 'on',
            'fields_list': '',
        })
        need = CustomNeed.objects.get(institute=inst, name='Transport Routes')
        self.assertRedirects(resp, reverse('custom_need_fields', args=[need.id]))
        self.assertTrue(need.pin_to_top)

        # Add typed sub-fields inside Transport Routes
        self.client.post(reverse('custom_need_fields', args=[need.id]), {
            'action': 'add_field',
            'label': 'Bus Type',
            'field_type': 'select',
            'options_csv': 'AC Bus, Non-AC Bus',
            'is_required': 'on',
            'display_order': 1,
        })
        self.client.post(reverse('custom_need_fields', args=[need.id]), {
            'action': 'add_field',
            'label': 'Monthly Charge',
            'field_type': 'number',
            'options_csv': '',
            'display_order': 2,
        })
        self.assertEqual(CustomNeedField.objects.filter(need=need).count(), 2)

        # Adding entry without required Bus Type is rejected
        self.client.post(reverse('custom_need_detail', args=[need.id]), {
            'action': 'add_entry',
            'title': 'Route 1',
            'field_bus_type': '',
            'field_monthly_charge': '1200',
            'status': 'active',
        })
        self.assertEqual(CustomNeedEntry.objects.filter(need=need).count(), 0)

        # Adding entry with required Bus Type succeeds
        self.client.post(reverse('custom_need_detail', args=[need.id]), {
            'action': 'add_entry',
            'title': 'Route 1',
            'field_bus_type': 'AC Bus',
            'field_monthly_charge': '1200',
            'status': 'active',
        })
        entry = CustomNeedEntry.objects.get(need=need, title='Route 1')
        self.assertEqual(entry.data['bus_type'], 'AC Bus')
        self.assertEqual(entry.data['monthly_charge'], '1200')

        # Main Top Bar shows Transport Routes on dashboard
        dash_resp = self.client.get(reverse('workspace_dashboard'))
        self.assertContains(dash_resp, 'Transport Routes')

    def test_core_module_subfields_for_students(self):
        user, inst, _ = self._create_institute('coref@inst.com', 'CoreField Inst', plan_slug='growth', status='active')
        self.client.force_login(user)

        self.client.post(reverse('module_subfields'), {
            'action': 'add',
            'target_module': 'students',
            'label': 'Blood Group',
            'field_type': 'select',
            'options_csv': 'A+, B+, O+',
            'is_required': 'on',
            'display_order': 1,
        })
        sf = ModuleSubField.objects.get(institute=inst, target_module='students', key='blood_group')
        self.assertEqual(sf.label, 'Blood Group')

        # Enroll student with sub-field value
        self.client.post(reverse('students_list'), {
            'full_name': 'Neha Verma',
            'phone': '9988776655',
            'admission_date': timezone.localdate().isoformat(),
            'status': 'active',
            'subfield_blood_group': 'O+',
        })
        stu = Student.objects.get(institute=inst, full_name='Neha Verma')
        self.assertEqual(stu.extra_data['blood_group'], 'O+')

    def test_course_code_auto_generated_from_institute_name(self):
        user1, inst1, _ = self._create_institute('aca@inst.com', 'Alpha Career Academy', plan_slug='growth', status='active')
        self.client.force_login(user1)

        self.client.post(reverse('courses_list'), {
            'form_type': 'course',
            'name': 'Physics Foundation',
            'code': '',
            'duration_months': '6',
            'monthly_fee': '2500',
            'admission_fee': '500',
            'is_active': 'on',
        })
        self.client.post(reverse('courses_list'), {
            'form_type': 'course',
            'name': 'Chemistry Target',
            'code': '',
            'duration_months': '12',
            'monthly_fee': '3000',
            'admission_fee': '500',
            'is_active': 'on',
        })
        codes = list(Course.objects.filter(institute=inst1).order_by('code').values_list('code', flat=True))
        self.assertEqual(codes, ['ACA-001', 'ACA-002'])

        # Single-word institute name
        _, inst2, _ = self._create_institute('vis@inst.com', 'Vision', plan_slug='starter', status='active')
        c_vis = Course.objects.create(institute=inst2, name='Full Stack Python', monthly_fee=Decimal('4000'))
        self.assertEqual(c_vis.code, 'VIS-001')

    def test_logo_upload_on_register_and_display_after_login(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                svg_logo = SimpleUploadedFile('brand.svg', b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', content_type='image/svg+xml')
                resp = self.client.post(reverse('register_institute'), {
                    'institute_name': 'Logo Academy',
                    'institute_type': 'coaching',
                    'city': 'Jaipur',
                    'owner_name': 'Amit Verma',
                    'email': 'amit@logoacademy.in',
                    'phone': '9812345678',
                    'password': 'password123',
                    'plan_slug': 'starter',
                    'logo': svg_logo,
                })
                self.assertRedirects(resp, reverse('onboarding_needs'))
                inst = Institute.objects.get(email='amit@logoacademy.in')
                self.assertTrue(bool(inst.logo))

                # Complete onboarding and verify logo renders on workspace dashboard
                self.client.post(reverse('onboarding_needs'), {'modules': ['courses', 'students', 'fees', 'custom_needs']})
                dash = self.client.get(reverse('workspace_dashboard'))
                self.assertEqual(dash.status_code, 200)
                self.assertContains(dash, inst.logo.url)

                # Update institute details & logo directly from dashboard drawer
                new_logo = SimpleUploadedFile('brand2.svg', b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"/></svg>', content_type='image/svg+xml')
                resp_edit = self.client.post(reverse('workspace_dashboard'), {
                    'action': 'update_profile',
                    'name': 'Logo Academy Pro',
                    'institute_type': 'coaching',
                    'phone': '9812345679',
                    'email': 'amit@logoacademy.in',
                    'city': 'Udaipur',
                    'logo': new_logo,
                })
                self.assertRedirects(resp_edit, reverse('workspace_dashboard'))
                inst.refresh_from_db()
                self.assertEqual(inst.name, 'Logo Academy Pro')
                self.assertEqual(inst.city, 'Udaipur')
                self.assertIn('brand2', inst.logo.name)

    def test_past_and_yesterday_dates_rejected_future_dates_allowed(self):
        user, inst, _ = self._create_institute('dates@inst.com', 'Dates Inst', plan_slug='growth', status='active')
        self.client.force_login(user)

        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()

        # Yesterday's admission_date must be rejected
        resp_past = self.client.post(reverse('students_list'), {
            'full_name': 'Past Student',
            'phone': '9000011111',
            'admission_date': yesterday,
            'status': 'active',
        })
        self.assertEqual(resp_past.status_code, 200)
        self.assertFalse(Student.objects.filter(institute=inst, full_name='Past Student').exists())

        # Tomorrow's admission_date is accepted
        resp_future = self.client.post(reverse('students_list'), {
            'full_name': 'Future Student',
            'phone': '9000022222',
            'admission_date': tomorrow,
            'status': 'active',
        })
        self.assertRedirects(resp_future, reverse('students_list'))
        self.assertTrue(Student.objects.filter(institute=inst, full_name='Future Student').exists())

        # Custom need date sub-field rejects yesterday
        need = CustomNeed.objects.create(institute=inst, name='Exams')
        CustomNeedField.objects.create(institute=inst, need=need, label='Exam Date', key='exam_date', field_type='date')
        self.client.post(reverse('custom_need_detail', args=[need.id]), {
            'action': 'add_entry',
            'title': 'Mock 1',
            'field_exam_date': yesterday,
            'status': 'active',
        })
        self.assertEqual(CustomNeedEntry.objects.filter(need=need).count(), 0)

    def test_exams_module_subscription_gating_and_subject_wise_flow(self):
        # 1. Starter plan does NOT include 'exams' by default -> gated
        u_starter, inst_starter, sub_starter = self._create_institute('ex_s@inst.com', 'Starter Exams', plan_slug='starter', status='active')
        self.client.force_login(u_starter)
        resp_gated = self.client.get(reverse('exams_list'))
        self.assertEqual(resp_gated.status_code, 302)
        self.assertIn('/app/needs/', resp_gated.url)

        # Turning on 'exams' as an add-on on Starter adds ₹249/mo to subscription breakdown
        self.client.post(reverse('manage_needs'), {
            'action': 'save_modules',
            'modules': ['courses', 'students', 'fees', 'exams', 'custom_needs'],
        })
        breakdown = sub_starter.calculate_monthly_breakdown()
        self.assertEqual(breakdown['addons_total'], Decimal('249.00'))

        # 2. Growth plan includes 'exams' at ₹0 add-on
        u_growth, inst_growth, _ = self._create_institute('ex_g@inst.com', 'Apex Science Academy', plan_slug='growth', status='active')
        self.client.force_login(u_growth)
        course = Course.objects.create(institute=inst_growth, name='Class 12 Science', monthly_fee=Decimal('2500'))
        stu1 = Student.objects.create(institute=inst_growth, full_name='Riya Sen', phone='9800011111', course=course)
        stu2 = Student.objects.create(institute=inst_growth, full_name='Kabir Mehta', phone='9800022222', course=course)

        # Create subjects
        self.client.post(reverse('exams_list'), {'form_type': 'subject', 'course': course.id, 'name': 'Physics', 'is_active': 'on'})
        self.client.post(reverse('exams_list'), {'form_type': 'subject', 'course': course.id, 'name': 'Mathematics', 'is_active': 'on'})
        s_phy = Subject.objects.get(institute=inst_growth, name='Physics')
        s_math = Subject.objects.get(institute=inst_growth, name='Mathematics')

        # Past exam date must be rejected
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        self.client.post(reverse('exams_list'), {
            'form_type': 'exam', 'title': 'Old Exam', 'exam_date': yesterday, 'subjects': [s_phy.id],
        })
        self.assertFalse(Exam.objects.filter(institute=inst_growth, title='Old Exam').exists())

        # Create exam for today with both subjects
        today_str = timezone.localdate().isoformat()
        resp_create = self.client.post(reverse('exams_list'), {
            'form_type': 'exam',
            'title': 'Mid Term Test',
            'course': course.id,
            'exam_date': today_str,
            'subjects': [s_phy.id, s_math.id],
        })
        exam = Exam.objects.get(institute=inst_growth, title='Mid Term Test')
        self.assertTrue(exam.exam_code.startswith('ASA-EXM-'))
        self.assertRedirects(resp_create, reverse('exam_detail', args=[exam.id]))
        self.assertEqual(exam.papers.count(), 2)

        p_phy = exam.papers.get(subject=s_phy)
        p_math = exam.papers.get(subject=s_math)

        # Enter subject-wise marks for Physics & Mathematics
        self.client.post(reverse('exam_detail', args=[exam.id]), {
            'action': 'save_marks',
            'paper_id': p_phy.id,
            f'marks_{stu1.id}': '92',
            f'marks_{stu2.id}': '28',
        })
        self.client.post(reverse('exam_detail', args=[exam.id]), {
            'action': 'save_marks',
            'paper_id': p_math.id,
            f'marks_{stu1.id}': '85',
            f'absent_{stu2.id}': 'on',
        })

        r1_phy = ExamResult.objects.get(paper=p_phy, student=stu1)
        r2_phy = ExamResult.objects.get(paper=p_phy, student=stu2)
        r2_math = ExamResult.objects.get(paper=p_math, student=stu2)
        self.assertEqual(r1_phy.grade, 'A+')
        self.assertTrue(r1_phy.is_passed)
        self.assertFalse(r2_phy.is_passed)
        self.assertTrue(r2_math.is_absent)
        self.assertEqual(r2_math.grade, 'AB')

        # Printable report card renders cleanly with totals
        rc = self.client.get(reverse('exam_report_card', args=[exam.id, stu1.id]))
        self.assertEqual(rc.status_code, 200)
        self.assertContains(rc, 'Physics')
        self.assertContains(rc, 'Mathematics')
        self.assertContains(rc, '177.00')

        # Tenant isolation: Starter institute cannot access Growth institute's exam
        self.client.force_login(u_starter)
        self.assertEqual(self.client.get(reverse('exam_detail', args=[exam.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse('exam_report_card', args=[exam.id, stu1.id])).status_code, 404)

    def test_question_paper_builder_and_printable_view(self):
        user, inst, _ = self._create_institute('qp@inst.com', 'QP Academy', plan_slug='growth', status='active')
        self.client.force_login(user)

        subj = Subject.objects.create(institute=inst, name='Computer Science')
        exam = Exam.objects.create(institute=inst, title='Term Exam', exam_date=timezone.localdate())
        paper = ExamSubjectPaper.objects.create(institute=inst, exam=exam, subject=subj, max_marks=Decimal('50'), passing_marks=Decimal('18'))

        # Add MCQ and Short Answer questions
        self.client.post(reverse('exam_detail', args=[exam.id]), {
            'action': 'add_question',
            'paper_id': paper.id,
            'section_title': 'Section A',
            'question_type': 'mcq',
            'marks': '2',
            'question_text': 'Which protocol is stateless?',
            'option_a': 'HTTP',
            'option_b': 'FTP',
            'option_c': 'SSH',
            'option_d': 'SMTP',
            'correct_answer': 'A) HTTP',
        })
        self.client.post(reverse('exam_detail', args=[exam.id]), {
            'action': 'add_question',
            'paper_id': paper.id,
            'section_title': 'Section B',
            'question_type': 'short',
            'marks': '5',
            'question_text': 'Explain Django ORM in 2 lines.',
            'correct_answer': 'Maps Python classes to database tables.',
        })
        self.assertEqual(ExamQuestion.objects.filter(paper=paper).count(), 2)
        self.assertEqual(paper.question_total_marks, Decimal('7.00'))

        # Printable question paper (student copy hides answer key; teacher copy ?key=1 shows it)
        resp_student = self.client.get(reverse('exam_question_paper_print', args=[exam.id, paper.id]))
        self.assertEqual(resp_student.status_code, 200)
        self.assertContains(resp_student, 'Which protocol is stateless?')
        self.assertNotContains(resp_student, 'Answer: A) HTTP')

        resp_key = self.client.get(reverse('exam_question_paper_print', args=[exam.id, paper.id]) + '?key=1')
        self.assertEqual(resp_key.status_code, 200)
        self.assertContains(resp_key, 'Answer: A) HTTP')

    def test_student_online_exam_portal_cbt_auto_grade_and_teacher_review(self):
        user_a, inst_a, _ = self._create_institute('cbt_a@inst.com', 'CBT Academy A', plan_slug='growth', status='active')
        _, inst_b, _ = self._create_institute('cbt_b@inst.com', 'CBT Academy B', plan_slug='growth', status='active')

        subj = Subject.objects.create(institute=inst_a, name='Physics')
        exam = Exam.objects.create(institute=inst_a, title='Weekly Test 1', exam_date=timezone.localdate())
        paper = ExamSubjectPaper.objects.create(
            institute=inst_a, exam=exam, subject=subj,
            max_marks=Decimal('10'), passing_marks=Decimal('4'), duration_minutes=45, is_online_enabled=True,
        )
        q_mcq = ExamQuestion.objects.create(
            institute=inst_a, paper=paper, question_number=1, question_type='mcq',
            marks=Decimal('3'), question_text='Unit of force?',
            option_a='Newton', option_b='Joule', option_c='Watt', option_d='Pascal',
            correct_answer='Option A',
        )
        q_tf = ExamQuestion.objects.create(
            institute=inst_a, paper=paper, question_number=2, question_type='true_false',
            marks=Decimal('2'), question_text='Light travels faster than sound.',
            correct_answer='True',
        )
        q_short = ExamQuestion.objects.create(
            institute=inst_a, paper=paper, question_number=3, question_type='short',
            marks=Decimal('5'), question_text='State Ohm law.',
            correct_answer='V = I * R at constant temperature.',
        )

        stu = Student.objects.create(
            institute=inst_a, full_name='Riya Sharma', phone='9876543210', status='active',
        )

        # 1. Public lookup verifies institute_code + student_id + phone and redirects to institute exam hall
        resp_lookup = self.client.post(reverse('online_exam_lookup'), {
            'institute_code': inst_a.code,
            'student_id': stu.student_id,
            'phone': '9876543210',
        }, follow=False)
        self.assertRedirects(resp_lookup, reverse('online_exam_portal', args=[inst_a.code]))
        self.client.post(reverse('online_exam_portal', args=[inst_a.code]), {'action': 'logout_student'})

        # 2. Student verification on institute portal rejects wrong phone, accepts matching student
        resp_bad = self.client.post(reverse('online_exam_portal', args=[inst_a.code]), {
            'action': 'verify_student',
            'student_id': stu.student_id,
            'phone': '1111111111',
        })
        self.assertEqual(resp_bad.status_code, 200)
        self.assertNotIn('online_exam_student_id', self.client.session)

        resp_ok = self.client.post(reverse('online_exam_portal', args=[inst_a.code]), {
            'action': 'verify_student',
            'student_id': stu.student_id,
            'phone': '9876543210',
        })
        self.assertRedirects(resp_ok, reverse('online_exam_portal', args=[inst_a.code]))

        # 3. Tenant isolation: Student verified for Institute A cannot open Institute B exam portal as verified
        resp_other = self.client.get(reverse('online_exam_portal', args=[inst_b.code]))
        self.assertEqual(resp_other.status_code, 200)
        self.assertNotContains(resp_other, 'Riya Sharma')

        # 4. CBT take exam GET & POST submission (auto-grades MCQ & T/F, stores short answer pending review)
        resp_take = self.client.get(reverse('online_exam_attempt', args=[inst_a.code, paper.id]))
        self.assertEqual(resp_take.status_code, 200)
        self.assertContains(resp_take, 'Unit of force?')

        resp_submit = self.client.post(reverse('online_exam_attempt', args=[inst_a.code, paper.id]), {
            f'q_{q_mcq.id}': 'A',
            f'q_{q_tf.id}': 'True',
            f'q_{q_short.id}': 'Current is directly proportional to voltage.',
            'elapsed_seconds': '320',
        })
        attempt = ExamAttempt.objects.get(paper=paper, student=stu)
        self.assertRedirects(resp_submit, reverse('online_exam_result', args=[inst_a.code, attempt.id]))
        self.assertEqual(attempt.auto_score, Decimal('5.00'))
        self.assertEqual(attempt.total_score, Decimal('5.00'))
        self.assertEqual(attempt.status, 'submitted')

        # Synced into ExamResult immediately
        synced_res = ExamResult.objects.get(paper=paper, student=stu)
        self.assertEqual(synced_res.marks_obtained, Decimal('5.00'))

        # Duplicate attempt redirects back to result page
        resp_dup = self.client.get(reverse('online_exam_attempt', args=[inst_a.code, paper.id]))
        self.assertRedirects(resp_dup, reverse('online_exam_result', args=[inst_a.code, attempt.id]))

        # 5. Teacher grades the descriptive question in Exam Detail -> updates attempt & ExamResult
        short_ans = ExamAnswer.objects.get(attempt=attempt, question=q_short)
        self.client.force_login(user_a)
        resp_grade = self.client.post(reverse('exam_detail', args=[exam.id]), {
            'action': 'grade_attempt',
            'paper_id': paper.id,
            'attempt_id': attempt.id,
            f'ans_marks_{short_ans.id}': '4.5',
        })
        self.assertEqual(resp_grade.status_code, 302)
        attempt.refresh_from_db()
        synced_res.refresh_from_db()
        self.assertEqual(attempt.status, 'evaluated')
        self.assertEqual(attempt.total_score, Decimal('9.50'))
        self.assertEqual(synced_res.marks_obtained, Decimal('9.50'))

        # 6. Paper created with default 100/35 aligns max & passing marks to question total on CBT submit
        subj2 = Subject.objects.create(institute=inst_a, name='Maths Quiz')
        paper2 = ExamSubjectPaper.objects.create(institute=inst_a, exam=exam, subject=subj2)  # default 100 / 35
        qm1 = ExamQuestion.objects.create(
            institute=inst_a, paper=paper2, question_number=1, question_type='mcq',
            marks=Decimal('1'), question_text='5 + 5 = ?', option_a='10', option_b='15', correct_answer='Option A',
        )
        qm2 = ExamQuestion.objects.create(
            institute=inst_a, paper=paper2, question_number=2, question_type='mcq',
            marks=Decimal('1'), question_text='5 * 5 = ?', option_a='20', option_c='25', correct_answer='Option C',
        )
        self.client.logout()
        self.client.post(reverse('online_exam_portal', args=[inst_a.code]), {
            'action': 'verify_student', 'student_id': stu.student_id, 'phone': '9876543210',
        })
        self.client.post(reverse('online_exam_attempt', args=[inst_a.code, paper2.id]), {
            f'q_{qm1.id}': 'A', f'q_{qm2.id}': 'C',
        })
        paper2.refresh_from_db()
        res2 = ExamResult.objects.get(paper=paper2, student=stu)
        self.assertEqual(paper2.max_marks, Decimal('2.00'))
        self.assertEqual(res2.marks_obtained, Decimal('2.00'))
        self.assertTrue(res2.is_passed)
        self.assertEqual(res2.grade, 'A+')
