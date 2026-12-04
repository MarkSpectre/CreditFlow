from django.contrib.auth.models import User
from django.db import models


class Document(models.Model):
    TYPE_CHOICES = [
        ('BANK_STATEMENT', 'Bank Statement'),
        ('GST_RETURN', 'GST Return'),
        ('KYC', 'KYC'),
        ('OTHER', 'Other'),
    ]
    STATUS_CHOICES = [
        ('UPLOADED', 'Uploaded'),
        ('PARSED', 'Parsed'),
        ('NEEDS_REVIEW', 'Needs Review'),
        ('FAILED', 'Failed'),
    ]

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='documents')
    application = models.ForeignKey(
        'analytics.LoanApplication', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='stored_documents',
    )
    info_request = models.ForeignKey(
        'analytics.InfoRequest', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='documents',
    )
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='OTHER')
    storage_path = models.CharField(max_length=255, unique=True)
    original_name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='UPLOADED')
    parse_result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.original_name} ({self.owner.email or self.owner.username})'
