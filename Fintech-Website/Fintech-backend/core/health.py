"""Minimal health check so frontend polling no longer logs 404s."""
from django.http import JsonResponse


def health(request):
    return JsonResponse({'status': 'ok'})
