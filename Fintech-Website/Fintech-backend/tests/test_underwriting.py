"""Loan math, application rules and underwriting thresholds (part 7)."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from analytics.loan_math import dscr, emi
from analytics.models import LoanApplication
from authentication.models import Bank, Profile

APPLY = '/api/analytics/loan/apply/'
SETTINGS = '/api/bank/settings/'


def _user(email, role, bank=None):
    user = User.objects.create_user(email, email=email, password='Strong-password-123!')
    Profile.objects.create(user=user, role=role, bank=bank)
    return user


class LoanMathTests(TestCase):
    def test_emi_zero_interest_and_bad_tenure(self):
        self.assertEqual(emi(12000, 0, 12), Decimal('1000.00'))
        with self.assertRaises(ValueError):
            emi(12000, 0, 0)

    def test_dscr_zero_obligations_capped(self):
        self.assertEqual(dscr(5000, 0), Decimal('5.00'))


class RuleTests(TestCase):
    def setUp(self):
        self.bank = Bank.objects.create(name='Rule Bank', code='RB')
        self.owner = _user('rule-owner@example.com', 'BUSINESS_OWNER')
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.body = {'bank': self.bank.id, 'requested_amount': 20000,
                     'tenure_months': 12, 'monthly_income': 30000}

    def test_second_active_application_conflicts(self):
        self.assertEqual(self.client.post(APPLY, self.body, format='json').status_code, 201)
        self.assertEqual(self.client.post(APPLY, self.body, format='json').status_code, 409)

    def test_cooldown_blocks_reapply_after_rejection(self):
        LoanApplication.objects.create(user=self.owner, bank=self.bank, requested_amount=20000,
                                       loan_purpose='Cap', tenure_months=12, monthly_income=30000,
                                       status='REJECTED')
        response = self.client.post(APPLY, self.body, format='json')
        self.assertEqual(response.status_code, 409)
        self.assertIn('reapply_allowed_at', response.json())

    def test_out_of_range_setting_is_rejected(self):
        client = APIClient()
        client.force_authenticate(_user('cfg-admin@example.com', 'BANK_ADMIN', self.bank))
        response = client.patch(SETTINGS, {'min_score_auto_approve': 9999}, format='json')
        self.assertEqual(response.status_code, 400)
