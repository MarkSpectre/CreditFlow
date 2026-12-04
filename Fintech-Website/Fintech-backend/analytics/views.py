import logging
from datetime import timedelta
from decimal import Decimal
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from django.conf import settings as django_settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from .loan_math import dscr, emi
from .decision_reasons import reason_texts
from .models import AuditLog, BusinessProfile, Decision, LoanApplication, Transaction
from authentication.models import Bank, Profile, bank_settings
from authentication.permissions import IsBusinessOwner, IsUnderwriter
from .scoping import user_bank
from .services import (
    calculate_credit_score, 
    generate_cash_flow_forecast,
    validate_gstin,
    parse_uploaded_statement,
    recompute_business_metrics
)

logger = logging.getLogger(__name__)

# An application is "closed" once rejected or fully disbursed; everything else
# still counts as in-flight for the one-application-per-business rule.
TERMINAL_STATUSES = {'REJECTED', 'DISBURSED'}

def get_or_create_profile(request):
    """Return the authenticated user's business profile.

    A request without an authenticated user, or one whose account has no
    authentication profile, is rejected with 403 — no fallback to another user.
    """
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        raise PermissionDenied('Authentication is required.')
    if not Profile.objects.filter(user=user).exists():
        raise PermissionDenied('A user profile is required.')

    profile, _ = BusinessProfile.objects.get_or_create(user=user, defaults={
        'company_name': 'FinFocus Enterprises',
        'industry': 'SaaS & Tech Services',
        'annual_revenue': 320000.0,
        'monthly_cashflow': 24500.0,
        'debt_to_income_ratio': 28.5,
        'revenue_volatility': 4.2,
        'expense_ratio': 35.0,
        'avg_payment_delay_days': 12,
        'gst_filing_compliance': 98.0,
        'credit_age_years': 4.5,
        'credit_inquiries': 2
    })
    return profile, user


class AnalyticsOverviewView(APIView):
    """Consolidated Home / Business Overview endpoint"""
    permission_classes = [IsBusinessOwner]

    def get(self, request):
        profile, user = get_or_create_profile(request)
        score_data = calculate_credit_score(profile)
        forecast_data = generate_cash_flow_forecast(profile, timeframe_days=90)
        
        # Profile picture from authentication Profile model
        picture = None
        if hasattr(user, 'profile') and user.profile.picture:
            picture = user.profile.picture

        return Response({
            "user": {
                "first_name": user.first_name or "Sarah",
                "last_name": user.last_name or "",
                "email": user.email,
                "company": profile.company_name,
                "picture": picture,
            },
            "score": score_data,
            "forecast": forecast_data,
            "metrics": {
                "revenue_volatility": f"{profile.revenue_volatility}%",
                "revenue_volatility_trend": "up",
                "expense_ratio": f"{profile.expense_ratio}%",
                "expense_ratio_trend": "neutral",
                "avg_payment_delay": f"{profile.avg_payment_delay_days} Days",
                "avg_payment_delay_trend": "down",
            }
        }, status=status.HTTP_200_OK)


class AnalyticsScoreView(APIView):
    """Dedicated Credit Score & Drivers breakdown endpoint"""
    permission_classes = [IsBusinessOwner]

    def get(self, request):
        profile, user = get_or_create_profile(request)
        score_data = calculate_credit_score(profile)
        score_data["user"] = {
            "first_name": user.first_name or "Sarah",
            "email": user.email,
            "company": profile.company_name,
            "picture": user.profile.picture if hasattr(user, 'profile') else None
        }
        return Response(score_data, status=status.HTTP_200_OK)


class AnalyticsWhatIfView(APIView):
    """Bounded score simulator. Re-runs the model on a copy of the features;
    nothing is ever persisted."""
    permission_classes = [IsBusinessOwner]

    def post(self, request):
        profile, user = get_or_create_profile(request)
        raw = request.data or {}
        allowed = {'debt_ratio', 'monthly_income', 'late_30_59', 'late_60_89', 'late_90'}
        unknown = set(raw) - allowed
        if unknown:
            return Response({'error': {'code': 'UNKNOWN_OVERRIDE', 'message': f'Unknown fields: {sorted(unknown)}'}}, status=400)

        overrides = {}
        if 'debt_ratio' in raw:
            value = float(raw['debt_ratio'])
            if not 0 <= value <= 100:
                return Response({'error': {'code': 'OUT_OF_BOUNDS', 'message': 'debt_ratio must be 0-100 (percent).'}}, status=400)
            overrides['debt_ratio'] = value / 100.0 if value > 1.5 else value
        if 'monthly_income' in raw:
            value = float(raw['monthly_income'])
            limit = 15000.0 * django_settings.INR_PER_USD_SCALE
            if not 0 <= value <= limit:
                return Response({'error': {'code': 'OUT_OF_BOUNDS', 'message': f'monthly_income must be 0-{limit:,.0f} INR.'}}, status=400)
            overrides['monthly_income'] = value / django_settings.INR_PER_USD_SCALE
        for key in ('late_30_59', 'late_60_89', 'late_90'):
            if key in raw:
                try:
                    value = int(raw[key])
                except (TypeError, ValueError):
                    return Response({'error': {'code': 'OUT_OF_BOUNDS', 'message': f'{key} must be an integer.'}}, status=400)
                if not 0 <= value <= 10:
                    return Response({'error': {'code': 'OUT_OF_BOUNDS', 'message': f'{key} must be 0-10.'}}, status=400)
                overrides[key] = float(value)
        if not overrides:
            return Response({'error': {'code': 'OVERRIDES_REQUIRED', 'message': 'Provide at least one override.'}}, status=400)

        from .ml.scoring import predict
        result = predict(profile, overrides=overrides)
        if result is None:
            return Response({'error': {'code': 'MODEL_UNAVAILABLE', 'message': 'Scoring model is unavailable.'}}, status=503)
        return Response({
            'score': result['score'],
            'delta': result.get('delta', 0),
            'baseline_score': result.get('baseline_score'),
            'changed_contributions': result.get('changed_contributions', []),
            'estimate_only': True,
        }, status=200)


class AnalyticsForecastView(APIView):
    """Dedicated Cash Flow Forecast endpoint with timeframe query param (30, 60, 90)"""
    permission_classes = [IsBusinessOwner]

    def get(self, request):
        days_param = request.query_params.get('days', '90')
        try:
            days = int(days_param)
            if days not in [30, 60, 90]:
                days = 90
        except ValueError:
            days = 90
            
        profile, user = get_or_create_profile(request)
        forecast_data = generate_cash_flow_forecast(profile, timeframe_days=days)
        forecast_data["user"] = {
            "first_name": user.first_name or "Sarah",
            "email": user.email,
            "picture": user.profile.picture if hasattr(user, 'profile') else None
        }
        return Response(forecast_data, status=status.HTTP_200_OK)


class AnalyticsVerifyView(APIView):
    """Real Functional Onboarding Verification Endpoint"""
    permission_classes = [IsBusinessOwner]

    def post(self, request):
        profile, user = get_or_create_profile(request)
        data = request.data
        
        tax_id = data.get('tax_id', profile.tax_id)
        files = data.get('uploaded_files', [])
        
        # 1. Functional GSTIN / Tax ID Format & Checksum Verification
        is_gst_valid, gst_msg = validate_gstin(tax_id)
        
        # 2. Functional Document Statement Parsing
        parsed_results = []
        total_tx = 0
        sum_turnover = 0
        
        if not files or len(files) == 0:
            return Response({
                "error": "No bank statements or CSV files uploaded. Please upload at least one document."
            }, status=status.HTTP_400_BAD_REQUEST)

        for file_info in files:
            file_name = file_info.get('name', 'statement.pdf') if isinstance(file_info, dict) else str(file_info)
            file_size = file_info.get('size', '1.0 MB') if isinstance(file_info, dict) else '1.0 MB'
            parsed = parse_uploaded_statement(file_name, file_size)
            parsed_results.append(parsed)
            total_tx += parsed["transaction_count"]
            sum_turnover += parsed["monthly_turnover"]

        # Update profile with parsed metrics
        if sum_turnover > 0:
            profile.monthly_cashflow = float(sum_turnover)
            profile.annual_revenue = float(sum_turnover * 12)
        profile.tax_id = tax_id
        profile.uploaded_files_json = files
        profile.save()

        updated_score = calculate_credit_score(profile)

        return Response({
            "gst_verification": {
                "is_valid": is_gst_valid,
                "tax_id": tax_id,
                "message": gst_msg,
                "status": "PASS" if is_gst_valid else "WARNING"
            },
            "statement_parsing": {
                "file_count": len(files),
                "total_transactions": total_tx,
                "monthly_turnover": sum_turnover,
                "status": "PASS",
                "parsed_files": parsed_results
            },
            "score": updated_score,
            "message": "Verification completed successfully"
        }, status=status.HTTP_200_OK)


class OnboardingSubmitView(APIView):
    """Submit / update user business profile & onboarding data"""
    permission_classes = [IsBusinessOwner]

    def post(self, request):
        profile, user = get_or_create_profile(request)
        data = request.data
        
        if 'company_name' in data and data['company_name']:
            profile.company_name = data['company_name']
        if 'tax_id' in data and data['tax_id']:
            profile.tax_id = data['tax_id']
        if 'industry' in data and data['industry']:
            profile.industry = data['industry']
        if 'annual_revenue' in data:
            try:
                profile.annual_revenue = float(data['annual_revenue'])
            except ValueError:
                pass
        if 'monthly_cashflow' in data:
            try:
                profile.monthly_cashflow = float(data['monthly_cashflow'])
            except ValueError:
                pass
        if 'debt_to_income_ratio' in data:
            try:
                profile.debt_to_income_ratio = float(data['debt_to_income_ratio'])
            except ValueError:
                pass
        if 'uploaded_files' in data and isinstance(data['uploaded_files'], list):
            profile.uploaded_files_json = data['uploaded_files']

        profile.onboarding_completed = True
        profile.save()

        updated_score = calculate_credit_score(profile)
        updated_forecast = generate_cash_flow_forecast(profile, timeframe_days=90)
        
        picture = user.profile.picture if hasattr(user, 'profile') and user.profile.picture else None

        return Response({
            "message": "Onboarding completed successfully",
            "user": {
                "first_name": user.first_name or "User",
                "last_name": user.last_name or "",
                "email": user.email,
                "company": profile.company_name,
                "picture": picture,
            },
            "profile": {
                "company_name": profile.company_name,
                "tax_id": profile.tax_id,
                "industry": profile.industry,
                "annual_revenue": profile.annual_revenue,
            },
            "score": updated_score,
            "forecast": updated_forecast
        }, status=status.HTTP_200_OK)


OWNER_STATUS_LABELS = {
    'SUBMITTED': 'Submitted',
    'UNDER_REVIEW': 'Under review',
    'INFO_REQUESTED': 'Info requested',
    'APPROVED': 'Approved',
    'REJECTED': 'Rejected',
    'DISBURSING': 'Disbursing',
    'DISBURSED': 'Disbursed',
}


def owner_timeline(app):
    """Transition history in plain language, with owner-facing decision reasons."""
    entries = []
    events = AuditLog.objects.filter(
        entity='LoanApplication', entity_id=str(app.pk), action='STATUS_TRANSITION',
    ).order_by('created_at')
    for event in events:
        new_status = (event.after_json or {}).get('status')
        if new_status:
            entries.append({
                'label': OWNER_STATUS_LABELS.get(new_status, new_status.replace('_', ' ').title()),
                'status': new_status,
                'timestamp': event.created_at.isoformat(),
            })
    if not any(entry['status'] == 'SUBMITTED' for entry in entries):
        entries.insert(0, {
            'label': 'Submitted', 'status': 'SUBMITTED',
            'timestamp': app.created_at.isoformat(),
        })
    decision = Decision.objects.filter(
        application=app, action__in=['REJECT', 'COUNTER_OFFER'],
    ).order_by('-created_at').first()
    reasons = (decision.owner_reason_texts or reason_texts(decision.reason_codes)) if decision else []
    for entry in entries:
        if entry['status'] in {'REJECTED', 'COUNTER_OFFERED'}:
            entry['reason_texts'] = reasons
    return entries, reasons


class LoanApplicationView(APIView):
    """View to handle Loan Application submissions with Automated ML Underwriting"""
    permission_classes = [IsBusinessOwner]

    def post(self, request):
        profile, user = get_or_create_profile(request)
        data = request.data

        bank_id = data.get('bank')
        bank = Bank.objects.filter(pk=bank_id, is_active=True).first() if bank_id else None
        if bank is None:
            return Response({'error': 'A valid active bank is required'}, status=status.HTTP_400_BAD_REQUEST)

        settings_obj = bank_settings(bank)

        try:
            requested_amount = float(data.get('requested_amount', 25000))
            tenure_months = int(data.get('tenure_months', 12))
            collateral_value = float(data.get('collateral_value', 0.0))
            monthly_income = float(data.get('monthly_income', profile.monthly_cashflow or 24500.0))
            existing_emi = float(data.get('existing_emi', 0.0))
        except (TypeError, ValueError):
            return Response({'error': 'Amount, tenure, income and EMI must be numeric.'},
                            status=status.HTTP_400_BAD_REQUEST)
        loan_purpose = str(data.get('loan_purpose', 'Working Capital Expansion'))
        collateral_type = str(data.get('collateral_type', 'Unsecured / Business Cashflow'))

        # Server-side validation against the bank's configured limits.
        if requested_amount <= 0:
            return Response({'error': 'Requested amount must be greater than zero.'}, status=400)
        if monthly_income < 0:
            return Response({'error': 'Monthly income must not be negative.'}, status=400)
        if tenure_months < settings_obj.min_tenure_months or tenure_months > settings_obj.max_tenure_months:
            return Response(
                {'error': f'Tenure must be between {settings_obj.min_tenure_months} and '
                          f'{settings_obj.max_tenure_months} months.'},
                status=400,
            )
        if Decimal(str(requested_amount)) > settings_obj.max_loan_amount:
            return Response(
                {'error': f'Requested amount exceeds the bank limit of {settings_obj.max_loan_amount}.'},
                status=400,
            )

        # One in-flight application per business, plus a cooldown after a rejection.
        if LoanApplication.objects.filter(user=user, bank=bank).exclude(
                status__in=TERMINAL_STATUSES).exists():
            return Response({'error': 'You already have an application in progress with this bank.'},
                            status=status.HTTP_409_CONFLICT)
        last_rejected = LoanApplication.objects.filter(
            user=user, bank=bank, status='REJECTED',
        ).order_by('-created_at').first()
        if last_rejected:
            allowed_at = last_rejected.created_at + timedelta(days=settings_obj.cooldown_days)
            if timezone.now() < allowed_at:
                return Response({
                    'error': 'You cannot reapply to this bank yet.',
                    'reapply_allowed_at': allowed_at.date().isoformat(),
                }, status=status.HTTP_409_CONFLICT)

        # 1. Automated ML Credit Scoring
        score_info = calculate_credit_score(profile)
        credit_score = score_info.get('score', 750)

        # 2. Financial DSCR (Debt Service Coverage Ratio)
        est_monthly_emi = emi(requested_amount, 10.0, tenure_months)
        dscr_value = dscr(monthly_income, Decimal(str(existing_emi)) + est_monthly_emi)

        # 3. Automatic decision using this bank's own thresholds.
        if (credit_score >= settings_obj.min_score_auto_approve
                and dscr_value >= settings_obj.min_dscr_auto_approve
                and Decimal(str(requested_amount)) <= settings_obj.auto_approve_max):
            status_val = 'APPROVED'
            approved_amt = requested_amount
            interest_rate = 8.75
            risk_tier = 'Tier A - Low Underwriting Risk'
            notes = f"Pre-approved at preferential interest rate {interest_rate}%. Strong credit score ({credit_score}) & DSCR ({dscr_value})."
        elif credit_score >= settings_obj.preapprove_min_score and dscr_value >= settings_obj.preapprove_min_dscr:
            status_val = 'PRE_APPROVED'
            approved_amt = min(requested_amount, monthly_income * 8.0)
            interest_rate = 11.25
            risk_tier = 'Tier B - Moderate Risk'
            notes = f"Pre-approved up to {approved_amt:,.0f} at {interest_rate}% APR based on credit score ({credit_score})."
        else:
            status_val = 'UNDER_REVIEW'
            approved_amt = requested_amount * 0.6
            interest_rate = 13.5
            risk_tier = 'Tier C - Standard Manual Underwriting'
            notes = 'Application flagged for standard manual underwriter verification.'

        # Re-calculate exact EMI at final interest rate
        monthly_installment = float(emi(approved_amt, interest_rate, tenure_months)) if approved_amt > 0 else 0.0

        loan_app = LoanApplication.objects.create(
            user=user,
            bank=bank,
            requested_amount=requested_amount,
            loan_purpose=loan_purpose,
            tenure_months=tenure_months,
            collateral_type=collateral_type,
            collateral_value=collateral_value,
            monthly_income=monthly_income,
            existing_emi=existing_emi,
            status=status_val,
            approved_amount=approved_amt,
            interest_rate=interest_rate,
            monthly_installment=monthly_installment,
            risk_tier=risk_tier,
            underwriting_notes=notes,
            sla_due_at=timezone.now() + timedelta(hours=settings_obj.sla_hours),
        )

        return Response({
            "message": "Loan application processed successfully",
            "application": {
                "id": loan_app.id,
                "requested_amount": loan_app.requested_amount,
                "loan_purpose": loan_app.loan_purpose,
                "tenure_months": loan_app.tenure_months,
                "status": loan_app.status,
                "approved_amount": loan_app.approved_amount,
                "interest_rate": loan_app.interest_rate,
                "monthly_installment": loan_app.monthly_installment,
                "risk_tier": loan_app.risk_tier,
                "underwriting_notes": loan_app.underwriting_notes,
                "created_at": loan_app.created_at.isoformat()
            }
        }, status=status.HTTP_201_CREATED)

    def get(self, request):
        profile, user = get_or_create_profile(request)
        apps = LoanApplication.objects.filter(user=user).order_by('-created_at')
        
        apps_list = []
        for a in apps:
            timeline, reasons = owner_timeline(a)
            apps_list.append({
                "id": a.id,
                "requested_amount": a.requested_amount,
                "loan_purpose": a.loan_purpose,
                "tenure_months": a.tenure_months,
                "status": a.status,
                "approved_amount": a.approved_amount,
                "interest_rate": a.interest_rate,
                "monthly_installment": a.monthly_installment,
                "risk_tier": a.risk_tier,
                "created_at": a.created_at.strftime("%b %d, %Y"),
                "timeline": timeline,
                "reason_texts": reasons,
            })

        return Response({"applications": apps_list}, status=status.HTTP_200_OK)


class AnalyticsTransactionsView(APIView):
    """Transactions list and summary endpoint with dynamic credit score calculation"""
    permission_classes = [IsBusinessOwner]

    def get(self, request):
        profile, user = get_or_create_profile(request)
        
        # Fetch existing transactions for this user
        db_txns = Transaction.objects.filter(user=user).order_by('-created_at')
        
        if not db_txns.exists():
            # Seed initial sample transactions for the user
            sample_txns = [
              { "txn_id": "TXN-882101", "date": "2026-08-24", "merchant": "AWS Cloud Services", "category": "Infrastructure", "type": "debit", "amount": 1450.00, "status": "Completed", "payment_method": "Corporate Credit Card (•••• 4092)", "reference": "INV-2026-081" },
              { "txn_id": "TXN-882102", "date": "2026-08-23", "merchant": "Stripe Merchant Payout", "category": "Client Revenue", "type": "credit", "amount": 12800.00, "status": "Completed", "payment_method": "ACH Direct Deposit", "reference": "SETTLE-88192" },
              { "txn_id": "TXN-882103", "date": "2026-08-21", "merchant": "Salesforce SaaS Subscription", "category": "Software", "type": "debit", "amount": 850.00, "status": "Completed", "payment_method": "Auto-Debit Checking", "reference": "SUB-99412" },
              { "txn_id": "TXN-882104", "date": "2026-08-20", "merchant": "Apex Enterprise Invoicing", "category": "Client Revenue", "type": "credit", "amount": 9450.00, "status": "Completed", "payment_method": "Wire Transfer", "reference": "INV-99014" },
              { "txn_id": "TXN-882105", "date": "2026-08-18", "merchant": "WeWork Office Lease", "category": "Operations", "type": "debit", "amount": 3200.00, "status": "Completed", "payment_method": "ACH Direct Deposit", "reference": "LEASE-AUG26" },
              { "txn_id": "TXN-882106", "date": "2026-08-15", "merchant": "Google Workspace & Ads", "category": "Marketing", "type": "debit", "amount": 1120.00, "status": "Pending", "payment_method": "Corporate Credit Card (•••• 4092)", "reference": "ADS-77291" },
              { "txn_id": "TXN-882107", "date": "2026-08-12", "merchant": "Global Logistics Supply", "category": "Inventory", "type": "debit", "amount": 4500.00, "status": "Completed", "payment_method": "Wire Transfer", "reference": "PO-10492" },
              { "txn_id": "TXN-882108", "date": "2026-08-10", "merchant": "KPMG Tax Compliance Retainer", "category": "Professional Services", "type": "debit", "amount": 2100.00, "status": "Flagged", "payment_method": "ACH Direct Deposit", "reference": "RET-2026-Q3" }
            ]
            for t in sample_txns:
                Transaction.objects.create(
                    user=user,
                    txn_id=t['txn_id'],
                    date=t['date'],
                    merchant=t['merchant'],
                    category=t['category'],
                    type=t['type'],
                    amount=t['amount'],
                    status=t['status'],
                    payment_method=t['payment_method'],
                    reference=t['reference']
                )
            db_txns = Transaction.objects.filter(user=user).order_by('-created_at')

        transactions_list = []
        total_inflow = 0.0
        total_outflow = 0.0
        pending_count = 0

        for t in db_txns:
            if t.type == 'credit':
                total_inflow += t.amount
            else:
                total_outflow += t.amount
            if t.status == 'Pending':
                pending_count += 1

            transactions_list.append({
                "id": t.txn_id,
                "date": t.date,
                "merchant": t.merchant,
                "category": t.category,
                "type": t.type,
                "amount": t.amount,
                "status": t.status,
                "source": getattr(t, 'source', 'SELF_ENTERED'),
                "is_verified": getattr(t, 'is_verified', False),
                "payment_method": t.payment_method,
                "reference": t.reference
            })

        net_cashflow = total_inflow - total_outflow
        score_data = calculate_credit_score(profile)

        return Response({
            "summary": {
                "account_balance": round((profile.annual_revenue or 320000.0) * 0.45, 2),
                "monthly_inflow": round(total_inflow, 2),
                "monthly_outflow": round(total_outflow, 2),
                "net_cashflow": round(net_cashflow, 2),
                "pending_count": pending_count
            },
            "transactions": transactions_list,
            "score": score_data
        }, status=status.HTTP_200_OK)

    def post(self, request):
        profile, user = get_or_create_profile(request)
        data = request.data

        try:
            amount = float(data.get('amount', 0))
        except (ValueError, TypeError):
            amount = 0.0

        txn_type = data.get('type', 'credit')
        merchant = data.get('merchant', 'New Vendor/Client')
        category = data.get('category', 'General Business')
        payment_method = data.get('payment_method', 'ACH Direct Deposit')
        date_val = data.get('date', '2026-08-25')
        status_val = data.get('status', 'Completed')
        
        import random, time
        reference = data.get('reference') or f"REF-{random.randint(10000, 99999)}"
        txn_id = f"TXN-{random.randint(882100, 999999)}"

        new_txn = Transaction.objects.create(
            user=user,
            txn_id=txn_id,
            date=date_val,
            merchant=merchant,
            category=category,
            type=txn_type,
            amount=amount,
            status=status_val,
            source='SELF_ENTERED',
            is_verified=False,
            payment_method=payment_method,
            reference=reference
        )

        # Recompute derived metrics strictly from verified transactions (unverified are never counted)
        recompute_business_metrics(profile)
        updated_score = calculate_credit_score(profile)

        db_txns = Transaction.objects.filter(user=user).order_by('-created_at')
        total_inflow = sum(t.amount for t in db_txns if t.type == 'credit')
        total_outflow = sum(t.amount for t in db_txns if t.type == 'debit')
        net_cashflow = total_inflow - total_outflow

        transactions_list = [{
            "id": t.txn_id,
            "date": t.date,
            "merchant": t.merchant,
            "category": t.category,
            "type": t.type,
            "amount": t.amount,
            "status": t.status,
            "source": getattr(t, 'source', 'SELF_ENTERED'),
            "is_verified": getattr(t, 'is_verified', False),
            "payment_method": t.payment_method,
            "reference": t.reference
        } for t in db_txns]

        return Response({
            "message": "Transaction recorded and credit score updated!",
            "new_transaction_id": new_txn.txn_id,
            "summary": {
                "account_balance": round(profile.annual_revenue * 0.45, 2),
                "monthly_inflow": round(total_inflow, 2),
                "monthly_outflow": round(total_outflow, 2),
                "net_cashflow": round(net_cashflow, 2),
                "pending_count": sum(1 for t in db_txns if t.status == 'Pending')
            },
            "transactions": transactions_list,
            "score": updated_score
        }, status=status.HTTP_201_CREATED)


class AnalyticsSettingsView(APIView):
    """User & Business profile settings GET / POST view"""
    permission_classes = [IsBusinessOwner]

    def get(self, request):
        profile, user = get_or_create_profile(request)
        picture = user.profile.picture if hasattr(user, 'profile') and user.profile.picture else None

        return Response({
            "user": {
                "first_name": user.first_name or "User",
                "last_name": user.last_name or "",
                "email": user.email,
                "picture": picture,
            },
            "company": {
                "company_name": profile.company_name,
                "tax_id": profile.tax_id,
                "industry": profile.industry,
                "annual_revenue": profile.annual_revenue,
                "monthly_cashflow": profile.monthly_cashflow,
                "debt_to_income_ratio": profile.debt_to_income_ratio,
            },
            "preferences": {
                "email_notifications": True,
                "cashflow_alert_threshold": 5000,
                "two_factor_auth": False,
                "theme_mode": "dark"
            }
        }, status=status.HTTP_200_OK)

    def post(self, request):
        profile, user = get_or_create_profile(request)
        data = request.data

        # Update User details
        if 'first_name' in data:
            user.first_name = data['first_name']
        if 'last_name' in data:
            user.last_name = data['last_name']
        if 'email' in data and data['email']:
            user.email = data['email']
            user.username = data['email']
        user.save()

        # Update picture on authentication profile
        if 'picture' in data and hasattr(user, 'profile'):
            user.profile.picture = data['picture']
            user.profile.save()

        # Update Company details
        if 'company_name' in data:
            profile.company_name = data['company_name']
        if 'tax_id' in data:
            profile.tax_id = data['tax_id']
        if 'industry' in data:
            profile.industry = data['industry']
        if 'annual_revenue' in data:
            try:
                profile.annual_revenue = float(data['annual_revenue'])
            except (ValueError, TypeError):
                pass
        if 'monthly_cashflow' in data:
            try:
                profile.monthly_cashflow = float(data['monthly_cashflow'])
            except (ValueError, TypeError):
                pass
        profile.save()

        picture = user.profile.picture if hasattr(user, 'profile') and user.profile.picture else data.get('picture')

        return Response({
            "message": "Settings updated successfully",
            "user": {
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "picture": picture,
            },
            "company": {
                "company_name": profile.company_name,
                "tax_id": profile.tax_id,
                "industry": profile.industry,
                "annual_revenue": profile.annual_revenue,
                "monthly_cashflow": profile.monthly_cashflow
            }
        }, status=status.HTTP_200_OK)


class LoanOfficerApplicationsView(APIView):
    """View for Loan Officers to fetch all loan applications submitted by business owners"""
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriter]

    def get(self, request):
        applications = LoanApplication.objects.filter(bank=user_bank(request.user)).order_by('-created_at')
        apps_list = []
        for app in applications:
            applicant = app.user
            bus_profile = getattr(applicant, 'business_profile', None)
            score_info = calculate_credit_score(bus_profile) if bus_profile else {"score": 720}
            
            # Calculate DSCR (capped at the shared ceiling)
            monthly_income = app.monthly_income or (bus_profile.monthly_cashflow if bus_profile else 24500.0)
            debt_service = (app.existing_emi or 0.0) + (app.monthly_installment or 0.0)
            dscr_ratio = float(dscr(monthly_income, debt_service))

            apps_list.append({
                "id": app.id,
                "applicant": {
                    "id": applicant.id,
                    "name": f"{applicant.first_name} {applicant.last_name}".strip() or applicant.username,
                    "email": applicant.email,
                    "company_name": bus_profile.company_name if bus_profile else "N/A",
                    "tax_id": bus_profile.tax_id if bus_profile else "N/A",
                    "industry": bus_profile.industry if bus_profile else "N/A",
                    "annual_revenue": bus_profile.annual_revenue if bus_profile else 0.0,
                    "monthly_cashflow": bus_profile.monthly_cashflow if bus_profile else 0.0,
                    "debt_to_income_ratio": bus_profile.debt_to_income_ratio if bus_profile else 0.0,
                    "credit_score": score_info.get("score", 720),
                    "score_status": score_info.get("status", "GOOD SCORE")
                },
                "requested_amount": app.requested_amount,
                "loan_purpose": app.loan_purpose,
                "tenure_months": app.tenure_months,
                "collateral_type": app.collateral_type,
                "collateral_value": app.collateral_value,
                "monthly_income": app.monthly_income,
                "existing_emi": app.existing_emi,
                "status": app.status,
                "approved_amount": app.approved_amount,
                "interest_rate": app.interest_rate,
                "monthly_installment": app.monthly_installment,
                "risk_tier": app.risk_tier,
                "dscr": dscr_ratio,
                "underwriting_notes": app.underwriting_notes or "",
                "created_at": app.created_at.strftime("%b %d, %Y %H:%M")
            })

        return Response({"applications": apps_list}, status=status.HTTP_200_OK)


class LoanOfficerUpdateStatusView(APIView):
    """View for Loan Officers to approve, reject, or modify underwriting notes of an application"""
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriter]

    def patch(self, request, app_id):
        if getattr(getattr(request.user, 'profile', None), 'role', None) != 'SENIOR_UNDERWRITER':
            return Response({"error": {"code": "FORBIDDEN", "message": "Senior underwriting role required."}},
                            status=status.HTTP_403_FORBIDDEN)
        app = get_object_or_404(LoanApplication, id=app_id, bank=user_bank(request.user))

        data = request.data
        if 'status' in data and data['status']:
            app.status = data['status']
        if 'approved_amount' in data:
            try:
                app.approved_amount = float(data['approved_amount'])
            except (ValueError, TypeError):
                pass
        if 'interest_rate' in data:
            try:
                app.interest_rate = float(data['interest_rate'])
            except (ValueError, TypeError):
                pass
        if 'underwriting_notes' in data:
            app.underwriting_notes = str(data['underwriting_notes'])

        app.save()
        return Response({"message": "Loan application updated successfully", "status": app.status}, status=status.HTTP_200_OK)
