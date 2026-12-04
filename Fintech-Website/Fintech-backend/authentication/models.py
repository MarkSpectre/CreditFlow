# Create your models here.
from django.db import models
from django.contrib.auth.models import User


class Bank(models.Model):
    name = models.CharField(max_length=255, unique=True)
    code = models.CharField(max_length=20, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='created_banks',
    )

    def __str__(self):
        return f"{self.name} ({self.code})"


class BankSettings(models.Model):
    """Per-bank underwriting configuration (one row per bank)."""

    bank = models.OneToOneField(Bank, on_delete=models.CASCADE, related_name='settings')

    # Auto-decision thresholds (read by the application intake + decision views).
    auto_approve_max = models.DecimalField(max_digits=14, decimal_places=2, default=500000)
    min_score_auto_approve = models.IntegerField(default=740)
    min_dscr_auto_approve = models.DecimalField(max_digits=6, decimal_places=2, default=1.25)
    preapprove_min_score = models.IntegerField(default=660)
    preapprove_min_dscr = models.DecimalField(max_digits=6, decimal_places=2, default=1.00)

    # Officer limits and bank-wide loan policy.
    junior_approval_limit = models.DecimalField(max_digits=14, decimal_places=2, default=100000)
    max_loan_amount = models.DecimalField(max_digits=14, decimal_places=2, default=1000000)
    min_tenure_months = models.PositiveIntegerField(default=1)
    max_tenure_months = models.PositiveIntegerField(default=120)
    cooldown_days = models.PositiveIntegerField(default=30)
    sla_hours = models.PositiveIntegerField(default=48)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'bank settings'

    def __str__(self):
        return f"Settings for {self.bank.code}"


class Profile(models.Model):
    ROLE_CHOICES = [
        ('BUSINESS_OWNER', 'Business Owner'),
        ('JUNIOR_UNDERWRITER', 'Junior Underwriter'),
        ('SENIOR_UNDERWRITER', 'Senior Underwriter'),
        ('BANK_ADMIN', 'Bank Admin'),
        ('PLATFORM_ADMIN', 'Platform Admin'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=30, choices=ROLE_CHOICES, default='BUSINESS_OWNER')
    picture = models.URLField(max_length=500, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    bank = models.ForeignKey(
        Bank, on_delete=models.PROTECT, null=True, blank=True, related_name='profiles',
    )
    must_change_password = models.BooleanField(default=False)
    temp_password_expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='created_profiles',
    )
    failed_login_count = models.IntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    email_notifications = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(role='BUSINESS_OWNER', bank__isnull=True)
                    | models.Q(role='PLATFORM_ADMIN', bank__isnull=True)
                    | models.Q(
                        role__in=[
                            'BANK_ADMIN',
                            'JUNIOR_UNDERWRITER',
                            'SENIOR_UNDERWRITER',
                        ],
                        bank__isnull=False,
                    )
                ),
                name='profile_role_bank_consistency',
            ),
        ]

    def __str__(self):
        return f"{self.user.email}'s Profile ({self.role})"


def get_user_bank(user):
    profile = getattr(user, 'profile', None)
    return profile.bank if profile else None


def bank_settings(bank):
    """Return a bank's underwriting settings, creating defaults if missing."""
    settings_obj, _ = BankSettings.objects.get_or_create(bank=bank)
    return settings_obj