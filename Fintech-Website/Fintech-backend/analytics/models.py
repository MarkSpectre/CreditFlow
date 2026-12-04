from django.db import models
from django.contrib.auth.models import User
from pgvector.django import HnswIndex, VectorField
from authentication.models import Bank

class BusinessProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='business_profile')
    company_name = models.CharField(max_length=255, default='FinFocus Enterprise')
    tax_id = models.CharField(max_length=50, default='27AAACF1234H1Z5')
    industry = models.CharField(max_length=100, default='SaaS & Tech Services')
    annual_revenue = models.FloatField(default=250000.0)
    monthly_cashflow = models.FloatField(default=20000.0)
    
    # Financial metrics for score & forecast modeling
    debt_to_income_ratio = models.FloatField(default=28.5) # e.g. 28.5%
    gst_filing_compliance = models.FloatField(default=98.0) # percentage of on-time filings
    revenue_volatility = models.FloatField(default=4.2) # percentage volatility
    credit_age_years = models.FloatField(default=4.5)
    credit_inquiries = models.IntegerField(default=2)
    avg_payment_delay_days = models.IntegerField(default=12)
    expense_ratio = models.FloatField(default=35.0) # 35%
    
    # Onboarding status & docs
    onboarding_completed = models.BooleanField(default=False)
    uploaded_files_json = models.JSONField(default=list, blank=True)
    
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.company_name} ({self.user.email})"


class LoanApplication(models.Model):
    STATUS_CHOICES = [
        ('SUBMITTED', 'Submitted'),
        ('INFO_REQUESTED', 'More Information Requested'),
        ('COUNTER_OFFERED', 'Counter Offered'),
        ('PENDING_SECOND_APPROVAL', 'Pending Second Approval'),
        ('APPROVED', 'Approved'),
        ('DISBURSING', 'Disbursing'),
        ('DISBURSED', 'Disbursed'),
        ('DISBURSEMENT_FAILED', 'Disbursement Failed'),
        ('PRE_APPROVED', 'Pre-Approved with Adjustments'),
        ('UNDER_REVIEW', 'Under Review'),
        ('REJECTED', 'Rejected'),
        ('ESCALATED', 'Escalated'),
        ('RETRYING', 'Retrying Disbursement'),
        ('FAILED_FINAL', 'Disbursement Failed Final'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='loan_applications')
    bank = models.ForeignKey(
        Bank, on_delete=models.PROTECT, null=True, blank=True, related_name='loan_applications'
    )
    requested_amount = models.FloatField()
    loan_purpose = models.CharField(max_length=100)
    tenure_months = models.IntegerField()
    collateral_type = models.CharField(max_length=100, default='Unsecured / Business Cashflow')
    collateral_value = models.FloatField(default=0.0)
    monthly_income = models.FloatField()
    existing_emi = models.FloatField(default=0.0)

    # Automated ML Underwriting outputs
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='UNDER_REVIEW')
    version = models.PositiveIntegerField(default=0)   # optimistic-lock counter
    approved_amount = models.FloatField(default=0.0)
    interest_rate = models.FloatField(default=10.5)
    monthly_installment = models.FloatField(default=0.0)
    risk_tier = models.CharField(max_length=50, default='Tier B - Moderate Risk')
    underwriting_notes = models.TextField(blank=True, null=True)
    assigned_to = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_applications'
    )
    sla_due_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_at = models.DateTimeField(auto_now_add=True)



class Transaction(models.Model):
    TRANSACTION_TYPES = [
        ('credit', 'Credit / Income'),
        ('debit', 'Debit / Expense'),
    ]
    STATUS_CHOICES = [
        ('Completed', 'Completed'),
        ('Pending', 'Pending'),
        ('Flagged', 'Flagged'),
    ]
    SOURCE_CHOICES = [
        ('SELF_ENTERED', 'Self Entered'),
        ('STATEMENT_PARSED', 'Statement Parsed'),
        ('SYSTEM', 'System'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='transactions')
    txn_id = models.CharField(max_length=50, unique=True)
    date = models.CharField(max_length=50)
    merchant = models.CharField(max_length=255)
    category = models.CharField(max_length=100)
    type = models.CharField(max_length=20, choices=TRANSACTION_TYPES)
    amount = models.FloatField()
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='Completed')
    source = models.CharField(max_length=30, choices=SOURCE_CHOICES, default='SELF_ENTERED')
    is_verified = models.BooleanField(default=False)
    payment_method = models.CharField(max_length=100, default='ACH Direct Deposit')
    reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.txn_id} - {self.merchant} (${self.amount})"


class Decision(models.Model):
    ACTION_CHOICES = [
        ('APPROVE', 'Approve'),
        ('COUNTER_OFFER', 'Counter offer'),
        ('REJECT', 'Reject'),
        ('REQUEST_INFO', 'Request more information'),
        ('ESCALATE', 'Escalate'),
        ('SECOND_APPROVE', 'Second approval'),
    ]

    application = models.ForeignKey(LoanApplication, on_delete=models.CASCADE, related_name='decisions')
    actor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='loan_decisions')
    action = models.CharField(max_length=30, choices=ACTION_CHOICES)
    approved_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    tenure_months = models.PositiveIntegerField(null=True, blank=True)
    interest_rate = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    conditions = models.JSONField(default=list, blank=True)
    reason_codes = models.JSONField(default=list, blank=True)
    owner_reason_texts = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True)
    ml_override_justification = models.TextField(blank=True)
    policy_version = models.CharField(max_length=40, blank=True)
    requires_second_approval = models.BooleanField(default=False)
    second_approver = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True, related_name='second_approved_decisions'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class InfoRequest(models.Model):
    STATUS_CHOICES = [
        ('OPEN', 'Open'),
        ('FULFILLED', 'Fulfilled'),
        ('EXPIRED', 'Expired'),
    ]

    application = models.ForeignKey(
        LoanApplication, on_delete=models.CASCADE, related_name='info_requests',
    )
    decision = models.ForeignKey(
        Decision, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='info_request',
    )
    requested_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='info_requests_made',
    )
    message = models.TextField()
    requested_document_types = models.JSONField(default=list, blank=True)
    due_date = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='OPEN')
    fulfilled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class AuditLog(models.Model):
    actor = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name='audit_events')
    action = models.CharField(max_length=80)
    entity = models.CharField(max_length=80)
    entity_id = models.CharField(max_length=80)
    before_json = models.JSONField(default=dict, blank=True)
    after_json = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    bank = models.ForeignKey(
        Bank, on_delete=models.PROTECT, null=True, blank=True,
        related_name='audit_events',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Policy(models.Model):
    version = models.CharField(max_length=40, unique=True)
    min_score = models.PositiveIntegerField(default=660)
    min_dscr = models.DecimalField(max_digits=6, decimal_places=2, default=1.00)
    max_amount = models.DecimalField(max_digits=14, decimal_places=2, default=1000000)
    tier_rules = models.JSONField(default=dict)
    sla_hours = models.PositiveIntegerField(default=48)
    maker_checker_threshold = models.DecimalField(max_digits=14, decimal_places=2, default=100000)
    auto_decision_rules = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_policies')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class ModelInfo(models.Model):
    version = models.CharField(max_length=40, unique=True)
    auc = models.DecimalField(max_digits=5, decimal_places=4, null=True, blank=True)
    ks = models.DecimalField(max_digits=5, decimal_places=4, null=True, blank=True)
    feature_importances = models.JSONField(default=list)
    drift = models.JSONField(default=list)
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Disbursement(models.Model):
    STATUS_CHOICES = [
        ('PROCESSING', 'Processing'),
        ('DISBURSED', 'Disbursed'),
        ('RETRYING', 'Retrying'),
        ('FAILED_FINAL', 'Failed'),
    ]

    application = models.OneToOneField(LoanApplication, on_delete=models.PROTECT, related_name='disbursement')
    idempotency_key = models.CharField(max_length=100, unique=True)
    gateway = models.CharField(max_length=30, default='SANDBOX')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PROCESSING')
    attempt_count = models.PositiveIntegerField(default=1)
    max_attempts = models.PositiveIntegerField(default=3)
    gateway_reference = models.CharField(max_length=120, blank=True)
    failure_reason = models.TextField(blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class DisbursementEvent(models.Model):
    disbursement = models.ForeignKey(Disbursement, on_delete=models.CASCADE, related_name='events')
    event_type = models.CharField(max_length=40)
    payload = models.JSONField(default=dict, blank=True)
    gateway_reference = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SavedFilter(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_filters')
    name = models.CharField(max_length=100)
    filters = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'name'], name='unique_saved_filter_per_user'),
        ]


class CreditScore(models.Model):
    application = models.ForeignKey(LoanApplication, on_delete=models.CASCADE, related_name='credit_scores')
    score = models.PositiveIntegerField()
    model_version = models.CharField(max_length=60)
    tier = models.CharField(max_length=50)
    # New rows store {'contributions': [...], 'rule_adjustments': [...], 'pd': ...};
    # older rows stored a plain list and remain readable.
    shap_json = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class BureauSnapshot(models.Model):
    """Bureau-derived factors for a business. No real bureau API exists, so
    snapshots are deterministic mocks seeded by profile id (is_mock=True)."""
    profile = models.OneToOneField(BusinessProfile, on_delete=models.CASCADE, related_name='bureau_snapshot')
    utilization = models.FloatField(default=0.3)
    open_credit_lines = models.PositiveIntegerField(default=4)
    late_30_59 = models.PositiveIntegerField(default=0)
    late_60_89 = models.PositiveIntegerField(default=0)
    late_90 = models.PositiveIntegerField(default=0)
    is_mock = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Bureau snapshot for {self.profile.company_name} (mock={self.is_mock})'


class AIMemo(models.Model):
    AUDIENCE_CHOICES = [
        ('loan_officer', 'Loan Officer'),
        ('business_owner', 'Business Owner'),
    ]

    application = models.ForeignKey(LoanApplication, on_delete=models.CASCADE, related_name='ai_memos')
    audience = models.CharField(max_length=30, choices=AUDIENCE_CHOICES)
    language = models.CharField(max_length=10)
    memo = models.JSONField(default=dict)
    fidelity = models.JSONField(default=dict)
    model_name = models.CharField(max_length=100)
    retrieved_chunk_ids = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(
                fields=['application', 'audience', 'language', 'created_at'],
                name='ai_memo_lookup_idx',
            ),
        ]
        ordering = ['-created_at']


class ConsentRecord(models.Model):
    PURPOSE_CHOICES = [
        ('VOICE_RECORDING', 'Voice recording'),
        ('DOCUMENT_AI', 'AI document processing'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='consents')
    purpose = models.CharField(max_length=30, choices=PURPOSE_CHOICES)
    version = models.CharField(max_length=20)
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'purpose'], name='unique_consent_user_purpose',
            ),
        ]


class AIAuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name='ai_audit_logs')
    endpoint = models.CharField(max_length=200)
    language = models.CharField(max_length=10, blank=True)
    application = models.ForeignKey(
        LoanApplication, on_delete=models.SET_NULL, null=True, blank=True, related_name='ai_audit_logs',
    )
    request_summary = models.JSONField(default=dict, blank=True)
    response_summary = models.JSONField(default=dict, blank=True)
    latency_ms = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=30)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class AIAudioCache(models.Model):
    application = models.ForeignKey(LoanApplication, on_delete=models.CASCADE, related_name='ai_audio_cache')
    language = models.CharField(max_length=10)
    audio = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['application', 'language'], name='unique_ai_audio_application_language',
            ),
        ]


class PolicyDocument(models.Model):
    AUDIENCE_CHOICES = [
        ('UNDERWRITER', 'Underwriter'),
        ('OWNER', 'Owner'),
        ('BOTH', 'Both'),
    ]
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('INACTIVE', 'Inactive'),
        ('DRAFT', 'Draft'),
    ]

    title = models.CharField(max_length=255)
    source = models.CharField(max_length=255)
    # NULL bank marks a platform-wide document visible to every tenant.
    bank = models.ForeignKey(
        Bank, on_delete=models.CASCADE, null=True, blank=True,
        related_name='policy_documents',
    )
    audience = models.CharField(max_length=12, choices=AUDIENCE_CHOICES, default='BOTH')
    version = models.CharField(max_length=40, default='1.0')
    effective_from = models.DateTimeField(null=True, blank=True)
    effective_to = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='ACTIVE')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['bank', 'source', 'version', 'title'],
                name='unique_policy_document_scope',
            ),
        ]
        indexes = [
            models.Index(fields=['bank', 'status'], name='policy_doc_scope_idx'),
        ]


class PolicyChunk(models.Model):
    AUDIENCE_CHOICES = PolicyDocument.AUDIENCE_CHOICES

    document = models.ForeignKey(PolicyDocument, on_delete=models.CASCADE, related_name='chunks')
    clause_id = models.CharField(max_length=40)
    heading = models.CharField(max_length=255)
    text = models.TextField()
    audience = models.CharField(max_length=12, choices=AUDIENCE_CHOICES, default='BOTH')
    language = models.CharField(max_length=10, default='en')
    embedding = VectorField(dimensions=1536)
    token_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['document', 'clause_id'],
                name='unique_policy_chunk_clause',
            ),
        ]
        indexes = [
            models.Index(fields=['audience'], name='policy_chunk_audience_idx'),
            HnswIndex(
                name='policy_chunk_embedding_hnsw',
                fields=['embedding'],
                m=16,
                ef_construction=64,
                opclasses=['vector_cosine_ops'],
            ),
        ]


class FinancialSnapshot(models.Model):
    application = models.ForeignKey(LoanApplication, on_delete=models.CASCADE, related_name='financial_snapshots')
    month = models.DateField()
    revenue = models.DecimalField(max_digits=14, decimal_places=2)
    operating_expenses = models.DecimalField(max_digits=14, decimal_places=2)
    net_operating_income = models.DecimalField(max_digits=14, decimal_places=2)
    debt_service = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ['month']
        constraints = [
            models.UniqueConstraint(fields=['application', 'month'], name='unique_financial_snapshot_month'),
        ]


class Document(models.Model):
    STATUS_CHOICES = [('PENDING', 'Pending'), ('VERIFIED', 'Verified'), ('REJECTED', 'Rejected')]
    application = models.ForeignKey(LoanApplication, on_delete=models.CASCADE, related_name='documents')
    name = models.CharField(max_length=255)
    document_type = models.CharField(max_length=50, default='OTHER')
    size = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    rejection_reason = models.TextField(blank=True)
    verified_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class Note(models.Model):
    application = models.ForeignKey(LoanApplication, on_delete=models.CASCADE, related_name='notes')
    author = models.ForeignKey(User, on_delete=models.PROTECT)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class ActivityEvent(models.Model):
    application = models.ForeignKey(LoanApplication, on_delete=models.CASCADE, related_name='activity_events')
    action = models.CharField(max_length=120)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class Job(models.Model):
    """A background task owned by one user; results are read via GET /api/jobs/{id}/."""
    STATUS_CHOICES = [
        ('PENDING', 'Pending'), ('STARTED', 'Started'),
        ('SUCCESS', 'Success'), ('FAILED', 'Failed'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='jobs')
    type = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    result = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']


class Notification(models.Model):
    TYPE_CHOICES = [
        ('ASSIGNMENT', 'Assignment'),
        ('SLA_BREACH', 'SLA breach'),
        ('SECOND_APPROVAL', 'Second approval'),
        ('DECISION', 'Decision'),
        ('INFO_REQUESTED', 'Info requested'),
        ('INFO_FULFILLED', 'Info fulfilled'),
        ('DISBURSEMENT', 'Disbursement'),
        ('DISBURSEMENT_FAILED', 'Disbursement failed'),
        ('DOCUMENT_PARSED', 'Document parsed'),
        ('POLICY_UPLOAD', 'Policy upload finished'),
    ]

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    notification_type = models.CharField(max_length=30, choices=TYPE_CHOICES)
    title = models.CharField(max_length=160)
    message = models.TextField()
    link = models.CharField(max_length=200, blank=True)
    entity = models.CharField(max_length=80, blank=True)
    entity_id = models.CharField(max_length=80, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
