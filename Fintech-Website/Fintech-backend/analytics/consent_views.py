"""Read/grant consent for voice recording and AI document processing."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .consent import CURRENT_VERSION, REQUIRED_PURPOSES
from .models import ConsentRecord


def _serialize(record):
    return {
        'purpose': record.purpose,
        'version': record.version,
        'granted_at': record.granted_at.isoformat(),
    }


class ConsentView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        granted = {
            record.purpose: _serialize(record)
            for record in ConsentRecord.objects.filter(user=request.user)
            if record.version == CURRENT_VERSION
        }
        return Response({
            'version': CURRENT_VERSION,
            'required': [
                {'purpose': purpose, 'granted': purpose in granted}
                for purpose in REQUIRED_PURPOSES
            ],
            'granted': granted,
        })

    def post(self, request):
        purpose = request.data.get('purpose')
        if purpose not in REQUIRED_PURPOSES:
            return Response({'error': 'Unknown consent purpose.'}, status=400)
        record, _ = ConsentRecord.objects.update_or_create(
            user=request.user, purpose=purpose,
            defaults={'version': CURRENT_VERSION},
        )
        return Response(_serialize(record), status=201)
