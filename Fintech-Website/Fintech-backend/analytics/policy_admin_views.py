"""Tenant-scoped policy document management for bank and platform admins."""
import os
from datetime import datetime
from pathlib import Path

from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import IsBankAdmin, IsPlatformAdmin

from .jobs import enqueue_job
from .models import AuditLog, PolicyDocument
from .policy_ingest import ALLOWED_EXTENSIONS, MAX_FILE_BYTES, file_path
from .scoping import user_bank


def _serialize(document):
    return {
        'id': document.pk,
        'title': document.title,
        'source': document.source,
        'bank': document.bank.name if document.bank else None,
        'audience': document.audience,
        'version': document.version,
        'effective_from': document.effective_from.isoformat() if document.effective_from else None,
        'effective_to': document.effective_to.isoformat() if document.effective_to else None,
        'status': document.status,
        'chunk_count': document.chunks.count(),
        'created_at': document.created_at.isoformat(),
    }


def _parse_dt(value):
    if not value:
        return None
    text = str(value).strip()
    parsed = parse_datetime(text)
    if parsed is None:
        parsed = datetime.fromisoformat(text)  # raises ValueError for bad input
    return timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed


def _error(code, message, http_status):
    return Response({'error': {'code': code, 'message': message}}, status=http_status)


class PolicyAdminBase(APIView):
    is_platform = False
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _queryset(self, request):
        documents = PolicyDocument.objects.all()
        if self.is_platform:
            return documents.filter(bank__isnull=True)
        bank = user_bank(request.user)
        return documents.filter(bank=bank) if bank else documents.none()

    def get(self, request):
        return Response({'policies': [
            _serialize(document)
            for document in self._queryset(request).order_by('-created_at')
        ]})

    def post(self, request):
        uploaded = request.FILES.get('file')
        if uploaded is None:
            return _error('FILE_REQUIRED', 'A policy file is required.', 400)
        if uploaded.size > MAX_FILE_BYTES:
            return _error('FILE_TOO_LARGE', 'Policy files must be 5 MB or smaller.', 400)
        name = os.path.basename(uploaded.name or 'policy')
        extension = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
        if extension not in ALLOWED_EXTENSIONS:
            return _error('INVALID_EXTENSION', 'Only md, txt and pdf files are allowed.', 400)
        content = uploaded.read()
        if extension == 'pdf' and not content.startswith(b'%PDF'):
            return _error('INVALID_SIGNATURE', 'File content is not a PDF.', 400)
        audience = (request.data.get('audience') or 'BOTH').upper()
        policy_status = (request.data.get('status') or 'ACTIVE').upper()
        if audience not in dict(PolicyDocument.AUDIENCE_CHOICES):
            return _error('INVALID_AUDIENCE', 'Unknown policy audience.', 400)
        if policy_status not in dict(PolicyDocument.STATUS_CHOICES):
            return _error('INVALID_STATUS', 'Unknown policy status.', 400)
        try:
            effective_from = _parse_dt(request.data.get('effective_from'))
            effective_to = _parse_dt(request.data.get('effective_to'))
        except ValueError:
            return _error('INVALID_DATE', 'Effective dates must be ISO dates or datetimes.', 400)
        title = (request.data.get('title') or '').strip() or Path(name).stem
        version = (request.data.get('version') or '1.0').strip()
        bank = None if self.is_platform else user_bank(request.user)
        document, _ = PolicyDocument.objects.update_or_create(
            bank=bank, title=title, source=name, version=version,
            defaults={
                'audience': audience, 'status': policy_status,
                'effective_from': effective_from, 'effective_to': effective_to,
            },
        )
        path = file_path(document)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        job = enqueue_job(
            request.user, 'policy_ingest', 'analytics.jobs.policy_ingest_task', document.pk,
        )
        AuditLog.objects.create(
            actor=request.user, action='POLICY_UPLOADED', entity='POLICY',
            entity_id=str(document.pk), reason=f'Uploaded {name} ({audience}).',
        )
        return Response({'policy': _serialize(document), 'job_id': job.id},
                        status=status.HTTP_202_ACCEPTED)


class PolicyDetailBase(APIView):
    is_platform = False

    def _document(self, request, pk):
        queryset = PolicyDocument.objects.all()
        if self.is_platform:
            queryset = queryset.filter(bank__isnull=True)
        else:
            bank = user_bank(request.user)
            queryset = queryset.filter(bank=bank) if bank else queryset.none()
        return get_object_or_404(queryset, pk=pk)

    def patch(self, request, pk):
        document = self._document(request, pk)
        if 'audience' in request.data:
            audience = str(request.data['audience']).upper()
            if audience not in dict(PolicyDocument.AUDIENCE_CHOICES):
                return _error('INVALID_AUDIENCE', 'Unknown policy audience.', 400)
            document.audience = audience
        if 'status' in request.data:
            policy_status = str(request.data['status']).upper()
            if policy_status not in dict(PolicyDocument.STATUS_CHOICES):
                return _error('INVALID_STATUS', 'Unknown policy status.', 400)
            document.status = policy_status
        if 'title' in request.data:
            document.title = str(request.data['title']).strip()[:255] or document.title
        if 'version' in request.data:
            document.version = str(request.data['version']).strip()[:40] or document.version
        try:
            if 'effective_from' in request.data:
                document.effective_from = _parse_dt(request.data['effective_from'])
            if 'effective_to' in request.data:
                document.effective_to = _parse_dt(request.data['effective_to'])
        except ValueError:
            return _error('INVALID_DATE', 'Effective dates must be ISO dates or datetimes.', 400)
        document.save()
        AuditLog.objects.create(
            actor=request.user, action='POLICY_UPDATED', entity='POLICY',
            entity_id=str(document.pk), reason=f'Status {document.status}.',
        )
        return Response(_serialize(document))

    def delete(self, request, pk):
        document = self._document(request, pk)
        path = file_path(document)
        document.delete()
        if path.parent.name == 'policy_uploads' and path.exists():
            path.unlink()
        AuditLog.objects.create(
            actor=request.user, action='POLICY_DELETED', entity='POLICY', entity_id=str(pk),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class BankPolicyView(PolicyAdminBase):
    permission_classes = [IsBankAdmin]


class BankPolicyDetailView(PolicyDetailBase):
    permission_classes = [IsBankAdmin]


class PlatformPolicyView(PolicyAdminBase):
    permission_classes = [IsPlatformAdmin]
    is_platform = True


class PlatformPolicyDetailView(PolicyDetailBase):
    permission_classes = [IsPlatformAdmin]
    is_platform = True
