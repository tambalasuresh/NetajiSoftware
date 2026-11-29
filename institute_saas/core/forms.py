from django import forms
from django.contrib.auth import authenticate
from core.models import Institute, InstituteMembership, User


def validate_logo_file(file):
    if not file:
        return file
    ext = (file.name.rsplit('.', 1)[-1] if '.' in file.name else '').lower()
    if ext not in ('png', 'jpg', 'jpeg', 'webp', 'svg', 'gif'):
        raise forms.ValidationError('Please upload a valid image file (PNG, JPG, WEBP, or SVG).')
    if file.size > 2 * 1024 * 1024:
        raise forms.ValidationError('Logo image must be under 2 MB.')
    return file


class InstituteRegistrationForm(forms.Form):
    institute_name = forms.CharField(
        max_length=160,
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Apex Career Academy'}),
    )
    institute_type = forms.ChoiceField(choices=Institute.INSTITUTE_TYPES)
    city = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Pune'}),
    )
    owner_name = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={'placeholder': 'Your full name'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'placeholder': 'owner@yourinstitute.com'}),
    )
    phone = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={'placeholder': '+91 98765 43210'}),
    )
    password = forms.CharField(
        min_length=6,
        widget=forms.PasswordInput(attrs={'placeholder': 'Create a strong password (min 6 chars)'}),
    )
    logo = forms.FileField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'accept': 'image/*,.svg'}),
    )
    plan_slug = forms.CharField(required=False, widget=forms.HiddenInput())

    def clean_logo(self):
        return validate_logo_file(self.cleaned_data.get('logo'))

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists. Please log in instead.')
        return email


class SaaSLoginForm(forms.Form):
    login_id = forms.CharField(
        label='Email or Username',
        widget=forms.TextInput(attrs={'placeholder': 'Enter email or username', 'autofocus': True}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Enter password'}),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        login_id = cleaned.get('login_id')
        password = cleaned.get('password')
        if login_id and password:
            user = authenticate(self.request, username=login_id, password=password)
            if user is None:
                raise forms.ValidationError('Invalid email/username or password.')
            if not user.is_active:
                raise forms.ValidationError('This account has been deactivated.')
            self.user_cache = user
        return cleaned


class InstituteProfileForm(forms.ModelForm):
    logo = forms.FileField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'accept': 'image/*,.svg'}),
    )

    class Meta:
        model = Institute
        fields = ['name', 'institute_type', 'phone', 'email', 'city', 'website', 'address', 'logo']
        widgets = {
            'address': forms.Textarea(attrs={'rows': 2}),
        }

    def clean_logo(self):
        return validate_logo_file(self.cleaned_data.get('logo'))


class TeamMemberInviteForm(forms.Form):
    full_name = forms.CharField(max_length=120)
    email = forms.EmailField()
    phone = forms.CharField(max_length=20, required=False)
    role = forms.ChoiceField(
        choices=[c for c in InstituteMembership.ROLES if c[0] != 'owner'],
    )
    password = forms.CharField(
        min_length=6,
        required=False,
        help_text='Required for new users; ignored if user already has a platform account.',
        widget=forms.PasswordInput(attrs={'placeholder': 'Temporary password for new user'}),
    )
