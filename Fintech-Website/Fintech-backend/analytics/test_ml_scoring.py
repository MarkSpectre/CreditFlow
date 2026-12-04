import numpy as np
import xgboost
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from analytics.models import BusinessProfile, Transaction
from analytics.services import calculate_credit_score
from .ml.feature_adapter import build_features
from .ml.model_loader import load_artifacts


class MLScoringTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='ml@example.com', email='ml@example.com')
        self.profile = BusinessProfile.objects.create(user=self.user, monthly_cashflow=25000)

    def test_fallback_to_rules_when_loader_fails(self):
        with patch('analytics.ml.scoring.load_artifacts', return_value=None):
            result = calculate_credit_score(self.profile)
        self.assertEqual(result['model_version'], 'rules-v1')

    def test_model_score_in_range_and_versioned(self):
        result = calculate_credit_score(self.profile)
        self.assertEqual(result['model_version'], 'xgb-v1')
        self.assertGreaterEqual(result['score'], 300)
        self.assertLessEqual(result['score'], 850)

    def test_out_of_range_income_is_clipped(self):
        Transaction.objects.create(
            user=self.user, txn_id='MLT1', date='2026-06-01', merchant='Sale',
            category='OTHER', type='credit', amount=99_999_999.0, is_verified=True,
        )
        self.profile.monthly_cashflow = 99_999_999.0
        self.profile.save()
        _, values = build_features(self.profile, load_artifacts()['metadata'])
        self.assertEqual(values['monthly_income'], 15000.0)

    def test_contributions_plus_bias_equal_margin(self):
        rng = np.random.default_rng(0)
        X = rng.normal(size=(200, 7))
        y = (X[:, 0] + X[:, 1] > 0).astype(int)
        booster = xgboost.XGBClassifier(n_estimators=3, max_depth=2).fit(X, y).get_booster()
        dmatrix = xgboost.DMatrix(X)
        margin = booster.predict(dmatrix, output_margin=True)
        contributions = booster.predict(dmatrix, pred_contribs=True)
        self.assertTrue(np.allclose(contributions.sum(axis=1), margin, atol=1e-4))
