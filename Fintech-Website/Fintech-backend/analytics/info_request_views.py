"""Underwriter information requests and the owner's fulfilment flow."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import IsBusinessOwner, IsUnderwriter

from .models import AuditLog, InfoRequest
from .notifications import notify_owner_event, notify_users
from .scoping import user_bank
from .state_machine import InvalidTransitionError, transition


def _serialize(info):
    return {
        'id': info.pk,
        'application_id': info.application_id,
        'application_status': info.application.status,
        'message': info.message,
        'requested_document_types': info.requested_document_types,
        'due_date': info.due_date.isoformat() if info.due_date else None,
        'status': info.status,
        'created_at': info.created_at.isoformat(),
        'documents': [
            {'id': doc.pk, 'type': doc.type, 'original_name': doc.original_name}
            for doc in info.documents.all()
        ],
    }


class OwnerInfoRequestView(APIView):
    permission_classes = [IsBusinessOwner]

    def get(self, request):
        infos = InfoRequest.objects.filter(
            application__user=request.user,
        ).select_related('application').order_by('-created_at')
        return Response({'info_requests': [_serialize(info) for info in infos]})


class OwnerInfoRequestFulfillView(APIView):
    permission_classes = [IsBusinessOwner]

    def post(self, request, pk):
        info = get_object_or_404(
            InfoRequest, pk=pk, application__user=request.user, status='OPEN',
        )
        documents = list(info.documents.filter(owner=request.user))
        if not documents:
            return Response(
                {'error': {'code': 'DOCUMENTS_REQUIRED',
                           'message': 'Attach at least one document to this request first.'}},
                status=400,
            )
        try:
            with transaction.atomic():
                transition(info.application, 'UNDER_REVIEW', request.user,
                           reason=f'Owner fulfilled information request #{info.pk}.')
                info.status = 'FULFILLED'
                info.fulfilled_at = timezone.now()
                info.save(update_fields=['status', 'fulfilled_at'])
                AuditLog.objects.create(
                    actor=request.user, action='INFO_REQUEST_FULFILLED',
                    entity='InfoRequest', entity_id=str(info.pk),
                    after_json={'status': 'FULFILLED', 'documents': [doc.pk for doc in documents]},
                    bank=info.application.bank,
                )
                notify_users(
                    [info.requested_by], 'INFO_FULFILLED', 'Information supplied',
                    f'Application #{info.application_id} is back under review.',
                    'LoanApplication', info.application_id, f'/applications/{info.application_id}',
                )
                notify_owner_event(
                    info.application.user, 'INFO_FULFILLED', 'Information received',
                    'Your documents were received and your application is back under review.',
                    '/dashboard/loan', entity_id=info.application_id,
                    email_body='We received the information you supplied. Your application '
                               'is back under review.',
                )
        except InvalidTransitionError as exc:
            return Response(
                {'error': {'code': 'INVALID_TRANSITION', 'message': str(exc)}}, status=409,
            )
        return Response({**_serialize(info), 'new_status': 'UNDER_REVIEW'})


class UnderwriterOpenRequestsView(APIView):
    permission_classes = [IsUnderwriter]

    def get(self, request):
        infos = InfoRequest.objects.filter(
            application__bank=user_bank(request.user), status='OPEN',
        ).select_related('application').order_by('due_date', 'created_at')
        return Response({
            'count': infos.count(),
            'info_requests': [_serialize(info) for info in infos],
        })
