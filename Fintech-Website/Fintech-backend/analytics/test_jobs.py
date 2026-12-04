from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from .jobs import run_job
from .models import Job


def _ok(): return {'answer': 42}
def _boom(): raise ValueError('boom')


class JobTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('owner', email='owner@jobs.test')
        self.other = User.objects.create_user('other', email='other@jobs.test')
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)

    def _run(self, name):
        job = Job.objects.create(user=self.owner, type='test')
        run_job(job.pk, f'analytics.test_jobs.{name}')
        return Job.objects.get(pk=job.pk)

    def test_lifecycle(self):
        ok, bad = self._run('_ok'), self._run('_boom')
        self.assertEqual((ok.status, ok.result), ('SUCCESS', {'answer': 42}))
        self.assertEqual((bad.status, bad.error), ('FAILED', 'boom'))

    def test_not_owner_gets_404(self):
        job = Job.objects.create(user=self.owner, type='test')
        self.assertEqual(self.client.get(f'/api/jobs/{job.pk}/').status_code, 200)
        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.get(f'/api/jobs/{job.pk}/').status_code, 404)
