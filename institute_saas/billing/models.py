from datetime import timedelta
from decimal import Decimal
from django.db import models
from django.utils import timezone
from core.models import Institute


class ModuleCatalog(models.Model):
    """Catalog of SaaS modules/needs that institutes can enable in their workspace."""

    key = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=100)
    tagline = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=40, default='layers')
    monthly_addon_price = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'))
    is_core = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'name']

    def __str__(self):
        return f'{self.name} (₹{self.monthly_addon_price}/mo)'


class SubscriptionPlan(models.Model):
    """Monthly SaaS subscription tiers."""

    slug = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=80)
    tagline = models.CharField(max_length=180)
    monthly_price = models.DecimalField(max_digits=10, decimal_places=2)
    trial_days = models.PositiveIntegerField(default=14)
    max_students = models.PositiveIntegerField(default=100, help_text='0 means unlimited')
    max_staff = models.PositiveIntegerField(default=10, help_text='0 means unlimited')
    max_custom_needs = models.PositiveIntegerField(default=3, help_text='0 means unlimited')
    included_modules = models.ManyToManyField(ModuleCatalog, blank=True, related_name='included_in_plans')
    is_popular = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'monthly_price']

    def included_keys(self):
        return set(self.included_modules.values_list('key', flat=True))

    def __str__(self):
        return f'{self.name} (₹{self.monthly_price}/mo)'


class InstituteSubscription(models.Model):
    """Tracks an institute's current monthly subscription and billing cycle."""

    STATUS_CHOICES = [
        ('trial', 'Free Trial'),
        ('active', 'Active'),
        ('past_due', 'Payment Pending'),
        ('expired', 'Expired'),
        ('cancelled', 'Cancelled'),
    ]

    institute = models.OneToOneField(Institute, on_delete=models.CASCADE, related_name='subscription')
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, related_name='subscriptions')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='trial')
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    auto_renew = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def effective_status(self):
        now = timezone.now()
        if self.status == 'cancelled':
            return 'cancelled'
        if self.status == 'past_due':
            return 'past_due'
        if self.status == 'trial':
            if self.trial_ends_at and self.trial_ends_at >= now:
                return 'trial'
            return 'expired'
        if self.status == 'active':
            if self.current_period_end and self.current_period_end >= now:
                return 'active'
            return 'expired'
        return 'expired'

    def is_valid(self):
        return self.effective_status() in ('trial', 'active')

    def days_remaining(self):
        now = timezone.now()
        target = self.trial_ends_at if self.status == 'trial' else self.current_period_end
        if not target:
            return 0
        delta = target - now
        return max(delta.days + (1 if delta.seconds > 0 and delta.days >= 0 else 0), 0)

    def calculate_monthly_breakdown(self, enabled_module_keys=None, plan_override=None):
        plan = plan_override or self.plan
        included = set(plan.included_modules.values_list('key', flat=True))
        if enabled_module_keys is None:
            enabled_module_keys = set(
                self.institute.module_configs.filter(is_enabled=True).values_list('module__key', flat=True)
            )
        else:
            enabled_module_keys = set(enabled_module_keys)

        addon_keys = enabled_module_keys - included
        addon_modules = list(ModuleCatalog.objects.filter(key__in=addon_keys, is_active=True))
        addons_total = sum((m.monthly_addon_price for m in addon_modules), Decimal('0.00'))
        subtotal = plan.monthly_price + addons_total
        gst = (subtotal * Decimal('0.18')).quantize(Decimal('0.01'))
        total = (subtotal + gst).quantize(Decimal('0.01'))
        return {
            'plan_price': plan.monthly_price,
            'addon_modules': addon_modules,
            'addons_total': addons_total,
            'subtotal': subtotal,
            'gst': gst,
            'total': total,
        }

    def activate_for_month(self, plan=None, days=30):
        now = timezone.now()
        if plan:
            self.plan = plan
        start = self.current_period_end if (self.status == 'active' and self.current_period_end and self.current_period_end > now) else now
        self.status = 'active'
        if not self.current_period_start or start == now:
            self.current_period_start = now
        self.current_period_end = start + timedelta(days=days)
        self.save()

    def __str__(self):
        return f'{self.institute.code} - {self.plan.name} ({self.effective_status()})'


class InstituteModuleConfig(models.Model):
    """Stores which modules/needs an institute has enabled."""

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='module_configs')
    module = models.ForeignKey(ModuleCatalog, on_delete=models.CASCADE, related_name='institute_configs')
    is_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('institute', 'module')
        ordering = ['module__display_order']

    def __str__(self):
        state = 'ON' if self.is_enabled else 'OFF'
        return f'{self.institute.code}: {self.module.key} [{state}]'


class SubscriptionInvoice(models.Model):
    """Monthly subscription payment and invoice ledger."""

    PAYMENT_METHODS = [
        ('upi', 'UPI Instant Pay'),
        ('card', 'Credit / Debit Card'),
        ('netbanking', 'Net Banking'),
        ('bank_transfer', 'Bank Transfer (Manual Approval)'),
        ('free_trial', 'Free Trial Activation'),
    ]

    PAYMENT_STATUS = [
        ('paid', 'Paid'),
        ('pending', 'Pending Verification'),
        ('failed', 'Failed'),
        ('rejected', 'Rejected'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='invoices')
    invoice_number = models.CharField(max_length=30, unique=True, editable=False)
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    plan_amount = models.DecimalField(max_digits=10, decimal_places=2)
    addons_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    gst_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    addon_modules_snapshot = models.JSONField(default=list, blank=True)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS, default='upi')
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS, default='paid')
    transaction_ref = models.CharField(max_length=100, blank=True)
    billing_period_start = models.DateField()
    billing_period_end = models.DateField()
    paid_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            ym = timezone.localdate().strftime('%Y%m')
            prefix = f'INV-{ym}-'
            seq = SubscriptionInvoice.objects.filter(invoice_number__startswith=prefix).count() + 1
            while True:
                candidate = f'{prefix}{seq:04d}'
                if not SubscriptionInvoice.objects.filter(invoice_number=candidate).exists():
                    self.invoice_number = candidate
                    break
                seq += 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.invoice_number} ({self.institute.code} - ₹{self.total_amount})'
