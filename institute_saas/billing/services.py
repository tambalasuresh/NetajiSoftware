from decimal import Decimal
from billing.models import InstituteModuleConfig, ModuleCatalog, SubscriptionPlan
from workspace.models import CustomNeed


MODULE_DEFINITIONS = [
    {
        'key': 'courses',
        'name': 'Courses & Batches',
        'tagline': 'Organize programs, schedules, and batch capacities',
        'description': 'Create courses, define monthly & admission fee structures, and manage batch timings.',
        'icon': 'book-open',
        'monthly_addon_price': Decimal('0.00'),
        'is_core': True,
        'display_order': 1,
    },
    {
        'key': 'students',
        'name': 'Student Admissions',
        'tagline': 'Auto-ID enrollment, parent contacts & batch mapping',
        'description': 'Register students with auto-generated institute IDs, track active/pending/left status.',
        'icon': 'users',
        'monthly_addon_price': Decimal('0.00'),
        'is_core': True,
        'display_order': 2,
    },
    {
        'key': 'fees',
        'name': 'Monthly Fee & Receipts',
        'tagline': 'Collect monthly tuition, discounts & printable receipts',
        'description': 'Generate monthly dues, accept partial or full UPI/Cash payments, and print receipts.',
        'icon': 'credit-card',
        'monthly_addon_price': Decimal('0.00'),
        'is_core': True,
        'display_order': 3,
    },
    {
        'key': 'attendance',
        'name': 'Daily Attendance',
        'tagline': 'Batch-wise attendance marking and monthly % tracking',
        'description': 'Mark Present, Absent, or Late daily and spot low-attendance students instantly.',
        'icon': 'check-square',
        'monthly_addon_price': Decimal('199.00'),
        'is_core': False,
        'display_order': 4,
    },
    {
        'key': 'staff',
        'name': 'Staff & Payroll',
        'tagline': 'Faculty directory and monthly salary payout slips',
        'description': 'Manage teachers/staff, record bonuses or deductions, and generate salary slips.',
        'icon': 'briefcase',
        'monthly_addon_price': Decimal('299.00'),
        'is_core': False,
        'display_order': 5,
    },
    {
        'key': 'finance',
        'name': 'Expenses & Cashflow',
        'tagline': 'Track rent, utilities, and monthly net institute profit',
        'description': 'Log operational expenses alongside fee collections and staff payroll for net profit.',
        'icon': 'trending-up',
        'monthly_addon_price': Decimal('299.00'),
        'is_core': False,
        'display_order': 6,
    },
    {
        'key': 'reports',
        'name': 'Reports & CSV Export',
        'tagline': 'Executive monthly summary and downloadable spreadsheets',
        'description': 'View monthly collection rates, pending dues, attendance %, and export CSV reports.',
        'icon': 'bar-chart-2',
        'monthly_addon_price': Decimal('199.00'),
        'is_core': False,
        'display_order': 7,
    },
    {
        'key': 'exams',
        'name': 'Exams & Results',
        'tagline': 'Conduct subject-wise exams, enter marks & print report cards',
        'description': 'Create exams per course/batch, schedule subject papers, record student marks, auto-grade, and print report cards.',
        'icon': 'award',
        'monthly_addon_price': Decimal('249.00'),
        'is_core': False,
        'display_order': 8,
    },
    {
        'key': 'custom_needs',
        'name': 'Custom Needs Builder',
        'tagline': 'Add any custom tracker your institute specifically needs',
        'description': 'Create custom modules like Library, Hostel, Transport, Leads, or Exam Batches with custom fields.',
        'icon': 'sliders',
        'monthly_addon_price': Decimal('0.00'),
        'is_core': True,
        'display_order': 9,
    },
]

PLAN_DEFINITIONS = [
    {
        'slug': 'starter',
        'name': 'Starter',
        'tagline': 'Best for coaching centers & tuition classes getting started',
        'monthly_price': Decimal('999.00'),
        'trial_days': 14,
        'max_students': 150,
        'max_staff': 8,
        'max_custom_needs': 3,
        'included_keys': ['courses', 'students', 'fees', 'custom_needs'],
        'is_popular': False,
        'display_order': 1,
    },
    {
        'slug': 'growth',
        'name': 'Growth',
        'tagline': 'Complete academic & payroll automation for growing institutes',
        'monthly_price': Decimal('2499.00'),
        'trial_days': 14,
        'max_students': 600,
        'max_staff': 30,
        'max_custom_needs': 10,
        'included_keys': ['courses', 'students', 'fees', 'attendance', 'staff', 'reports', 'exams', 'custom_needs'],
        'is_popular': True,
        'display_order': 2,
    },
    {
        'slug': 'enterprise',
        'name': 'Enterprise',
        'tagline': 'Unlimited scale, full finance suite & custom institute workflows',
        'monthly_price': Decimal('4999.00'),
        'trial_days': 14,
        'max_students': 0,
        'max_staff': 0,
        'max_custom_needs': 0,
        'included_keys': [
            'courses', 'students', 'fees', 'attendance',
            'staff', 'finance', 'reports', 'exams', 'custom_needs',
        ],
        'is_popular': False,
        'display_order': 3,
    },
]

CUSTOM_NEED_TEMPLATES = {
    'enquiries': {
        'name': 'Admission Enquiries & Leads',
        'category': 'communication',
        'description': 'Track walk-in/phone student enquiries, interested course, and follow-up date.',
        'field_schema': [
            {'key': 'phone', 'label': 'Phone Number', 'type': 'text'},
            {'key': 'interested_course', 'label': 'Interested Course', 'type': 'text'},
            {'key': 'follow_up_date', 'label': 'Follow-up Date', 'type': 'date'},
            {'key': 'source', 'label': 'Lead Source', 'type': 'text'},
        ],
    },
    'library': {
        'name': 'Library & Book Lending',
        'category': 'inventory',
        'description': 'Manage reference books, shelf numbers, and student issue/return tracking.',
        'field_schema': [
            {'key': 'isbn_or_code', 'label': 'Book Code', 'type': 'text'},
            {'key': 'author', 'label': 'Author', 'type': 'text'},
            {'key': 'issued_to', 'label': 'Issued To (Student)', 'type': 'text'},
            {'key': 'due_date', 'label': 'Return Due Date', 'type': 'date'},
        ],
    },
    'transport': {
        'name': 'Bus & Transport Routes',
        'category': 'transport',
        'description': 'Coordinate institute vans/buses, driver details, and monthly route charges.',
        'field_schema': [
            {'key': 'vehicle_no', 'label': 'Vehicle No', 'type': 'text'},
            {'key': 'driver_name', 'label': 'Driver & Contact', 'type': 'text'},
            {'key': 'stops', 'label': 'Pickup Stops', 'type': 'text'},
            {'key': 'monthly_charge', 'label': 'Monthly Fee (₹)', 'type': 'number'},
        ],
    },
    'hostel': {
        'name': 'Hostel Room Allocation',
        'category': 'facilities',
        'description': 'Track hostel rooms, bed capacity, warden notes, and monthly mess/room fees.',
        'field_schema': [
            {'key': 'room_no', 'label': 'Room / Wing', 'type': 'text'},
            {'key': 'occupants', 'label': 'Occupants', 'type': 'text'},
            {'key': 'capacity', 'label': 'Bed Capacity', 'type': 'number'},
            {'key': 'monthly_rent', 'label': 'Monthly Charge (₹)', 'type': 'number'},
        ],
    },
    'exams': {
        'name': 'Mock Tests & Exam Results',
        'category': 'academics',
        'description': 'Schedule weekly tests, record topper scores, and track batch performance.',
        'field_schema': [
            {'key': 'subject', 'label': 'Subject / Test', 'type': 'text'},
            {'key': 'exam_date', 'label': 'Exam Date', 'type': 'date'},
            {'key': 'max_marks', 'label': 'Max Marks', 'type': 'number'},
            {'key': 'top_scorer', 'label': 'Top Scorer', 'type': 'text'},
        ],
    },
}


def ensure_catalog_seeded():
    """Idempotently ensure ModuleCatalog and SubscriptionPlan rows exist."""
    module_map = {}
    for item in MODULE_DEFINITIONS:
        mod, _ = ModuleCatalog.objects.update_or_create(
            key=item['key'],
            defaults={
                'name': item['name'],
                'tagline': item['tagline'],
                'description': item['description'],
                'icon': item['icon'],
                'monthly_addon_price': item['monthly_addon_price'],
                'is_core': item['is_core'],
                'is_active': True,
                'display_order': item['display_order'],
            },
        )
        module_map[mod.key] = mod

    plans = []
    for pdef in PLAN_DEFINITIONS:
        plan, _ = SubscriptionPlan.objects.update_or_create(
            slug=pdef['slug'],
            defaults={
                'name': pdef['name'],
                'tagline': pdef['tagline'],
                'monthly_price': pdef['monthly_price'],
                'trial_days': pdef['trial_days'],
                'max_students': pdef['max_students'],
                'max_staff': pdef['max_staff'],
                'max_custom_needs': pdef['max_custom_needs'],
                'is_popular': pdef['is_popular'],
                'is_active': True,
                'display_order': pdef['display_order'],
            },
        )
        plan.included_modules.set([module_map[k] for k in pdef['included_keys'] if k in module_map])
        plans.append(plan)
    return plans, list(module_map.values())


def sync_institute_modules(institute, selected_keys):
    """Enable selected modules for an institute and disable unselected ones."""
    selected = set(selected_keys)
    # Core modules remain enabled by default if passed or always available
    all_modules = ModuleCatalog.objects.filter(is_active=True)
    for mod in all_modules:
        InstituteModuleConfig.objects.update_or_create(
            institute=institute,
            module=mod,
            defaults={'is_enabled': mod.key in selected},
        )


def create_custom_need_from_template(institute, template_key):
    tpl = CUSTOM_NEED_TEMPLATES.get(template_key)
    if not tpl:
        return None
    need, _ = CustomNeed.objects.get_or_create(
        institute=institute,
        name=tpl['name'],
        defaults={
            'category': tpl['category'],
            'description': tpl['description'],
            'field_schema': tpl['field_schema'],
            'pin_to_top': True,
            'is_active': True,
        },
    )
    need.get_subfields()
    return need
