from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from analytics.models import BusinessProfile, BureauSnapshot
from analytics.services import generate_cash_flow_forecast
from authentication.models import Profile


class ForecastAndWhatIfTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='fc@example.com', email='fc@example.com')
        Profile.objects.create(user=self.user, role='BUSINESS_OWNER')
        self.profile = BusinessProfile.objects.create(user=self.user, monthly_cashflow=24500)
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_insufficient_verified_data_is_illustrative(self):
        result = generate_cash_flow_forecast(self.profile)
        self.assertTrue(result['insufficient_data'])
        self.assertTrue(result['illustrative'])

    def test_what_if_does_not_modify_stored_data(self):
        BureauSnapshot.objects.create(profile=self.profile, utilization=0.4, open_credit_lines=5, late_30_59=1)
        before = (BusinessProfile.objects.get(pk=self.profile.pk).debt_to_income_ratio,
                  BureauSnapshot.objects.get(profile=self.profile).utilization)
        response = self.client.post('/api/analytics/what-if/', {
            'debt_ratio': 90, 'monthly_income': 500000, 'late_30_59': 5,
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['estimate_only'])
        after = (BusinessProfile.objects.get(pk=self.profile.pk).debt_to_income_ratio,
                 BureauSnapshot.objects.get(profile=self.profile).utilization)
        self.assertEqual(before, after)

    def test_out_of_bounds_overrides_rejected(self):
        response = self.client.post('/api/analytics/what-if/', {'debt_ratio': 150})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['error']['code'], 'OUT_OF_BOUNDS')
