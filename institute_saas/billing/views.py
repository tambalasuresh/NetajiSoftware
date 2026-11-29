from datetime import timedelta
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from billing.models import (
    InstituteModuleConfig,
    InstituteSubscription,
    ModuleCatalog,
    SubscriptionInvoice,
    SubscriptionPlan,
)
from billing.services import CUSTOM_NEED_TEMPLATES, create_custom_need_from_template, ensure_catalog_seeded, sync_institute_modules
from core.decorators import institute_required, platform_admin_required, role_required
from core.models import Institute
from workspace.models import CustomNeed, StaffMember, Student


@institute_required()
def billing_overview(request):
    ensure_catalog_seeded()
    institute = request.institute
    sub = request.subscription
    plans = list(SubscriptionPlan.objects.filter(is_active=True).order_by('display_order'))
    invoices = list(institute.invoices.select_related('plan').all())
    breakdown = sub.calculate_monthly_breakdown()

    student_count = Student.objects.filter(institute=institute).exclude(status='left').count()
    staff_count = StaffMember.objects.filter(institute=institute, is_active=True).count()
    custom_need_count = CustomNeed.objects.filter(institute=institute, is_active=True).count()

    return render(
        request,
        'billing/overview.html',
        {
            'plans': plans,
            'invoices': invoices,
            'breakdown': breakdown,
            'usage': {
                'students': student_count,
                'staff': staff_count,
                'custom_needs': custom_need_count,
            },
        },
    )


@role_required('owner', 'admin')
@transaction.atomic
def billing_checkout(request):
    ensure_catalog_seeded()
    institute = request.institute
    sub = request.subscription
    plans = list(SubscriptionPlan.objects.filter(is_active=True).order_by('display_order'))

    plan_slug = request.POST.get('plan_slug') or request.GET.get('plan') or sub.plan.slug
    selected_plan = SubscriptionPlan.objects.filter(slug=plan_slug, is_active=True).first() or sub.plan
    breakdown = sub.calculate_monthly_breakdown(plan_override=selected_plan)

    if request.method == 'POST' and request.POST.get('confirm_checkout') == '1':
        payment_method = request.POST.get('payment_method', 'upi')
        tx_ref = (request.POST.get('transaction_ref') or '').strip()

        now = timezone.now()
        today = timezone.localdate()
        period_start = today
        if sub.status == 'active' and sub.current_period_end and sub.current_period_end > now:
            period_start = sub.current_period_end.date()
        period_end = period_start + timedelta(days=30)

        is_instant = payment_method in ('upi', 'card', 'netbanking')
        invoice = SubscriptionInvoice.objects.create(
            institute=institute,
            plan=selected_plan,
            plan_amount=breakdown['plan_price'],
            addons_amount=breakdown['addons_total'],
            gst_amount=breakdown['gst'],
            total_amount=breakdown['total'],
            addon_modules_snapshot=[
                {'key': m.key, 'name': m.name, 'price': str(m.monthly_addon_price)}
                for m in breakdown['addon_modules']
            ],
            payment_method=payment_method,
            payment_status='paid' if is_instant else 'pending',
            transaction_ref=tx_ref or (f'PAY-{now.strftime("%Y%m%d%H%M%S")}' if is_instant else ''),
            billing_period_start=period_start,
            billing_period_end=period_end,
            paid_at=now if is_instant else None,
            notes=(
                'Monthly subscription activated via instant online checkout.'
                if is_instant
                else 'Awaiting SaaS platform administrator verification.'
            ),
        )

        if is_instant:
            sub.activate_for_month(plan=selected_plan, days=30)
            messages.success(
                request,
                f'Payment successful! {selected_plan.name} plan activated for 30 days. Invoice {invoice.invoice_number} generated.',
            )
            return redirect('invoice_detail', invoice_id=invoice.id)
        else:
            messages.info(
                request,
                f'Bank transfer invoice {invoice.invoice_number} submitted for verification. A platform admin can approve it in /platform/.',
            )
            return redirect('billing_overview')

    return render(
        request,
        'billing/checkout.html',
        {
            'plans': plans,
            'selected_plan': selected_plan,
            'breakdown': breakdown,
        },
    )


@institute_required()
def invoice_detail(request, invoice_id):
    invoice = get_object_or_404(
        SubscriptionInvoice.objects.select_related('institute', 'plan'),
        pk=invoice_id,
        institute=request.institute,
    )
    return render(request, 'billing/invoice_detail.html', {'invoice': invoice})


@institute_required()
def manage_needs(request):
    """Allow an institute to customize its modules & custom needs anytime after login."""
    ensure_catalog_seeded()
    institute = request.institute
    sub = request.subscription
    modules = list(ModuleCatalog.objects.filter(is_active=True).order_by('display_order'))
    highlight = request.GET.get('highlight')

    if request.method == 'POST':
        if not request.membership.can_manage_modules():
            messages.error(request, 'Only Owner or Admin can modify enabled modules.')
            return redirect('manage_needs')

        action = request.POST.get('action', 'save_modules')
        if action == 'save_modules':
            selected = request.POST.getlist('modules')
            if not selected:
                selected = ['courses', 'students', 'fees', 'custom_needs']
            sync_institute_modules(institute, selected)
            messages.success(request, 'Institute modules updated! Your workspace sidebar reflects your active needs.')
        elif action == 'update_logo':
            logo_file = request.FILES.get('logo')
            if not logo_file:
                messages.error(request, 'Please select a logo image to upload.')
            else:
                ext = (logo_file.name.rsplit('.', 1)[-1] if '.' in logo_file.name else '').lower()
                if ext not in ('png', 'jpg', 'jpeg', 'webp', 'svg', 'gif'):
                    messages.error(request, 'Invalid file type. Upload PNG, JPG, WEBP, or SVG.')
                elif logo_file.size > 2 * 1024 * 1024:
                    messages.error(request, 'Logo image must be under 2 MB.')
                else:
                    institute.logo = logo_file
                    institute.save(update_fields=['logo'])
                    messages.success(request, 'Institute logo updated!')
        elif action == 'add_template':
            tpl_key = request.POST.get('template_key')
            need = create_custom_need_from_template(institute, tpl_key)
            if need:
                InstituteModuleConfig.objects.update_or_create(
                    institute=institute,
                    module=ModuleCatalog.objects.get(key='custom_needs'),
                    defaults={'is_enabled': True},
                )
                messages.success(request, f'Added custom need "{need.name}" to your workspace.')
        return redirect('manage_needs')

    enabled_keys = set(
        institute.module_configs.filter(is_enabled=True).values_list('module__key', flat=True)
    )
    included_keys = sub.plan.included_keys() if sub else set()
    breakdown = sub.calculate_monthly_breakdown() if sub else None
    custom_needs = list(institute.custom_needs.all())

    return render(
        request,
        'billing/manage_needs.html',
        {
            'modules': modules,
            'enabled_keys': enabled_keys,
            'included_keys': included_keys,
            'breakdown': breakdown,
            'custom_needs': custom_needs,
            'templates_catalog': CUSTOM_NEED_TEMPLATES,
            'highlight': highlight,
        },
    )


@platform_admin_required
def platform_dashboard(request):
    """SaaS Super-Admin console to monitor all institutes, MRR, and pending invoices."""
    ensure_catalog_seeded()
    institutes = list(
        Institute.objects.select_related('owner', 'subscription', 'subscription__plan')
        .all()
        .order_by('-created_at')
    )
    pending_invoices = list(
        SubscriptionInvoice.objects.select_related('institute', 'plan')
        .filter(payment_status='pending')
        .order_by('-created_at')
    )
    recent_invoices = list(
        SubscriptionInvoice.objects.select_related('institute', 'plan')
        .all()
        .order_by('-created_at')[:12]
    )

    total_revenue = (
        SubscriptionInvoice.objects.filter(payment_status='paid').aggregate(total=Sum('total_amount'))['total']
        or 0
    )
    active_count = sum(1 for i in institutes if hasattr(i, 'subscription') and i.subscription.effective_status() == 'active')
    trial_count = sum(1 for i in institutes if hasattr(i, 'subscription') and i.subscription.effective_status() == 'trial')
    mrr = sum(
        (i.subscription.calculate_monthly_breakdown()['subtotal'] for i in institutes if hasattr(i, 'subscription') and i.subscription.effective_status() == 'active'),
        0,
    )

    return render(
        request,
        'billing/platform_dashboard.html',
        {
            'institutes': institutes,
            'pending_invoices': pending_invoices,
            'recent_invoices': recent_invoices,
            'metrics': {
                'total_institutes': len(institutes),
                'active_count': active_count,
                'trial_count': trial_count,
                'total_revenue': total_revenue,
                'mrr': mrr,
            },
        },
    )


@platform_admin_required
@transaction.atomic
def platform_invoice_action(request, invoice_id):
    invoice = get_object_or_404(SubscriptionInvoice.objects.select_related('institute', 'plan'), pk=invoice_id)
    if request.method == 'POST':
        decision = request.POST.get('decision')
        if decision == 'approve' and invoice.payment_status == 'pending':
            invoice.payment_status = 'paid'
            invoice.paid_at = timezone.now()
            invoice.notes = f'{invoice.notes}\nApproved by platform admin {request.user.email}.'.strip()
            invoice.save()
            invoice.institute.subscription.activate_for_month(plan=invoice.plan, days=30)
            messages.success(request, f'Invoice {invoice.invoice_number} approved and {invoice.institute.name} activated for 30 days.')
        elif decision == 'reject' and invoice.payment_status == 'pending':
            invoice.payment_status = 'rejected'
            invoice.save()
            messages.warning(request, f'Invoice {invoice.invoice_number} marked as rejected.')
    return redirect('platform_dashboard')


@platform_admin_required
def platform_institute_action(request, institute_id):
    inst = get_object_or_404(Institute, pk=institute_id)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'toggle_active':
            inst.is_active = not inst.is_active
            inst.save(update_fields=['is_active'])
            messages.success(request, f'{inst.name} is now {"Active" if inst.is_active else "Suspended"}.')
        elif action == 'extend_trial' and hasattr(inst, 'subscription'):
            sub = inst.subscription
            base = sub.trial_ends_at if (sub.trial_ends_at and sub.trial_ends_at > timezone.now()) else timezone.now()
            sub.status = 'trial'
            sub.trial_ends_at = base + timedelta(days=7)
            sub.save()
            messages.success(request, f'Extended trial for {inst.name} by 7 days.')
        elif action == 'grant_month' and hasattr(inst, 'subscription'):
            inst.subscription.activate_for_month(days=30)
            messages.success(request, f'Activated 30-day subscription for {inst.name}.')
    return redirect('platform_dashboard')
