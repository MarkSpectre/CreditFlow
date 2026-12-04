"""Read-only status/result endpoint for a user's background jobs."""
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Job


class JobDetailView(APIView):
    # Uses the project's default PortalJWTAuthentication, so the
    # password-change gate also applies to job polling.
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        job = get_object_or_404(Job, pk=pk, user=request.user)
        return Response({
            'id': job.pk,
            'type': job.type,
            'status': job.status,
            'result': job.result,
            'error': job.error,
            'created_at': job.created_at.isoformat(),
            'finished_at': job.finished_at.isoformat() if job.finished_at else None,
        })
