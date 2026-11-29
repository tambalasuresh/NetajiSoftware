import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.text import slugify


class User(AbstractUser):
    """Custom platform user supporting institute owners, staff, and SaaS admins."""

    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    is_platform_admin = models.BooleanField(default=False)

    def __str__(self):
        return self.get_full_name() or self.username


class Institute(models.Model):
    """Tenant organization subscribed to the monthly SaaS platform."""

    INSTITUTE_TYPES = [
        ('coaching', 'Coaching Center'),
        ('school', 'School / Academy'),
        ('college', 'College / Degree Institute'),
        ('training', 'IT / Skill Training Center'),
        ('tuition', 'Tuition / Study Circle'),
        ('other', 'Other Institute'),
    ]

    BRAND_COLORS = [
        ('indigo', 'Indigo'),
        ('emerald', 'Emerald'),
        ('blue', 'Ocean Blue'),
        ('violet', 'Violet'),
        ('amber', 'Amber'),
        ('rose', 'Rose'),
    ]

    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    code = models.CharField(max_length=20, unique=True, editable=False)
    institute_type = models.CharField(max_length=30, choices=INSTITUTE_TYPES, default='coaching')
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='owned_institutes')
    email = models.EmailField()
    phone = models.CharField(max_length=20)
    city = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    website = models.URLField(blank=True)
    logo = models.FileField(upload_to='institute_logos/', null=True, blank=True)
    brand_color = models.CharField(max_length=20, choices=BRAND_COLORS, default='indigo')
    onboarding_completed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:140] or 'institute'
            candidate = base
            counter = 1
            while Institute.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                counter += 1
                candidate = f'{base}-{counter}'
            self.slug = candidate
        if not self.code:
            self.code = self._generate_code()
        super().save(*args, **kwargs)

    @classmethod
    def _generate_code(cls):
        prefix = 'INS'
        count = cls.objects.count() + 101
        while True:
            code = f'{prefix}{count:03d}'
            if not cls.objects.filter(code=code).exists():
                return code
            count += 1

    @property
    def initials(self):
        words = [w[0].upper() for w in self.name.split() if w]
        return ''.join(words[:2]) or 'IN'

    def __str__(self):
        return f'{self.name} ({self.code})'


class InstituteMembership(models.Model):
    """Maps users to institutes with role-based permissions."""

    ROLES = [
        ('owner', 'Institute Owner'),
        ('admin', 'Institute Admin'),
        ('accountant', 'Accountant / Billing'),
        ('teacher', 'Teacher / Faculty'),
        ('staff', 'Coordinator / Staff'),
    ]

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='institute_memberships')
    role = models.CharField(max_length=20, choices=ROLES, default='staff')
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('institute', 'user')
        ordering = ['role', 'user__first_name']

    def can_manage_billing(self):
        return self.role in ('owner', 'admin')

    def can_manage_modules(self):
        return self.role in ('owner', 'admin')

    def can_manage_team(self):
        return self.role in ('owner', 'admin')

    def can_manage_finance(self):
        return self.role in ('owner', 'admin', 'accountant')

    def can_manage_academics(self):
        return self.role in ('owner', 'admin', 'teacher', 'staff')

    def __str__(self):
        return f'{self.user} @ {self.institute.code} ({self.role})'
