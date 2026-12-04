import os

from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from analytics.consent import has_consent
from analytics.jobs import enqueue_job
from analytics.models import AuditLog, InfoRequest
from authentication.permissions import IsBusinessOwner
from . import storage
from .models import Document

MAX_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = ('pdf', 'csv')
PDF_MAGIC = b'%PDF-'
# Signatures that prove a "csv" is really some binary file (pdf/exe/png/jpg/gif/zip/gz/ico).
BINARY_MAGICS = (
    b'%PDF-', b'MZ', b'\x89PNG', b'\xff\xd8\xff', b'GIF8',
    b'PK\x03\x04', b'\x1f\x8b', b'\x00\x00\x01\x00', b'BM',
)


def _error(code, message, status):
    return Response({'error': {'code': code, 'message': message}}, status=status)


def _serialize(document, include_parse=False):
    data = {
        'id': document.pk,
        'application_id': document.application_id,
        'info_request_id': document.info_request_id,
        'type': document.type,
        'original_name': document.original_name,
        'size': document.size,
        'status': document.status,
        'created_at': document.created_at.isoformat(),
    }
    if include_parse:
        data['parse'] = document.parse_result or {}
    return data


def _signature_ok(extension, content):
    if extension == 'pdf':
        return content.startswith(PDF_MAGIC)
    if content.startswith(BINARY_MAGICS):
        return False
    try:
        content.decode('utf-8')
    except UnicodeDecodeError:
        return False
    return True


def _audit(request, action, document, after=None):
    bank = document.application.bank_id if document.application_id else None
    AuditLog.objects.create(
        actor=request.user, action=action, entity='Document', entity_id=str(document.pk),
        after_json=after or {}, ip=request.META.get('REMOTE_ADDR') or None, bank_id=bank,
    )


class DocumentListCreateView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsBusinessOwner]

    def get(self, request):
        documents = Document.objects.filter(owner=request.user)
        return Response({'documents': [_serialize(d) for d in documents]})

    def post(self, request):
        uploaded = request.FILES.get('file')
        if uploaded is None:
            return _error('FILE_REQUIRED', 'A file is required.', 400)
        if uploaded.size > MAX_SIZE:
            return _error('FILE_TOO_LARGE', 'Files must be 10 MB or smaller.', 400)
        info = None
        if request.data.get('info_request_id'):
            info = get_object_or_404(
                InfoRequest, pk=request.data['info_request_id'],
                application__user=request.user, status='OPEN',
            )
            supplied_application = request.data.get('application_id')
            if supplied_application and str(supplied_application) != str(info.application_id):
                return _error('INVALID_INFO_REQUEST', 'Document does not match this request.', 400)

        default_type = info.requested_document_types[0] if info and info.requested_document_types else 'OTHER'
        doc_type = str(request.data.get('type') or default_type).upper()
        if doc_type not in dict(Document.TYPE_CHOICES):
            return _error('INVALID_TYPE', 'Unknown document type.', 400)
        name = os.path.basename(uploaded.name or 'file')
        extension = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
        if extension not in ALLOWED_EXTENSIONS:
            return _error('INVALID_EXTENSION', 'Only pdf and csv files are allowed.', 400)
        content = uploaded.read()
        if not _signature_ok(extension, content):
            return _error('INVALID_SIGNATURE', 'File content does not match its extension.', 400)
        if extension == 'csv' and not has_consent(request.user, 'DOCUMENT_AI'):
            return _error('CONSENT_REQUIRED', 'Grant AI document processing consent first.', 403)
        try:
            path = storage.upload(request.user.id, extension, content)
        except RuntimeError:
            return _error('UPLOAD_FAILED', 'Could not store the file.', 502)
        document = Document.objects.create(
            owner=request.user, application=info.application if info else None,
            info_request=info, type=doc_type, storage_path=path,
            original_name=name, size=len(content), status='UPLOADED',
        )
        _audit(request, 'DOCUMENT_UPLOADED', document, after={
            'type': document.type, 'original_name': document.original_name,
            'size': document.size,
        })
        if document.storage_path.lower().endswith('.csv'):
            # Parsing can be slow; hand it to the ORM-backed worker queue.
            job = enqueue_job(
                request.user, 'document', 'analytics.jobs.document_task',
                document.pk, request.user.id, request.path,
            )
            data = _serialize(document)
            data['job_id'] = job.pk
            return Response(data, status=202)
        return Response(_serialize(document), status=201)


class DocumentSignedUrlView(APIView):
    authentication_classes = [JWTAuthentication]

    def get(self, request, pk):
        document = get_object_or_404(Document, pk=pk)
        profile = getattr(request.user, 'profile', None)
        role = getattr(profile, 'role', '')
        allowed = document.owner_id == request.user.id
        if not allowed and role in ('JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'BANK_ADMIN'):
            application = document.application
            if application is not None and profile.bank_id is not None \
                    and profile.bank_id == application.bank_id:
                allowed = True
        if not allowed:
            return _error('NOT_FOUND', 'Document not found.', 404)
        try:
            url = storage.create_signed_url(document.storage_path)
        except RuntimeError:
            return _error('SIGNING_FAILED', 'Could not create a signed URL.', 502)
        _audit(request, 'DOCUMENT_DOWNLOADED', document)
        return Response({'url': url, 'expires_in': storage.SIGNED_URL_TTL})


class DocumentDeleteView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsBusinessOwner]

    def delete(self, request, pk):
        document = get_object_or_404(Document, pk=pk, owner=request.user)
        if document.application_id is not None:
            return _error(
                'DOCUMENT_ATTACHED',
                'Documents attached to an application cannot be deleted.',
                status=409,
            )
        try:
            storage.delete(document.storage_path)
        except RuntimeError:
            pass  # object already gone from storage; remove the row anyway
        document.delete()
        return Response(status=204)
