from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from .models import Profile
from analytics.models import BusinessProfile


class UserProfileView(APIView):
    """Endpoint to fetch logged-in user profile from database"""
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        profile, _ = Profile.objects.get_or_create(user=user)
        bus_profile, _ = BusinessProfile.objects.get_or_create(user=user)

        return Response({
            'user': {
                'id': user.id,
                'email': user.email,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'role': profile.role,
                'onboarding_completed': bus_profile.onboarding_completed,
                'picture': profile.picture
            }
        }, status=status.HTTP_200_OK)
