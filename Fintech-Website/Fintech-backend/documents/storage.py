"""Supabase Storage client for the private ``documents`` bucket.

Uses raw REST calls so no extra pip dependency is needed.  The project URL is
taken from ``SUPABASE_URL`` when set, otherwise derived from the ``DATABASE_URL``
project ref (``postgres.<ref>@...`` / ``postgres.<ref>.pooler...``).
"""
import os
import re
import uuid

import requests
from django.conf import settings

BUCKET = 'documents'
SIGNED_URL_TTL = 60  # seconds


def _project_url():
    url = (getattr(settings, 'SUPABASE_URL', '') or '').strip()
    if url:
        return url.rstrip('/')
    match = re.search(r'postgres\.([a-z0-9]{20})', os.environ.get('DATABASE_URL', ''))
    if match:
        return f'https://{match.group(1)}.supabase.co'
    return ''


def _headers(extra=None):
    headers = {
        'Authorization': f'Bearer {settings.SUPABASE_SERVICE_KEY}',
    }
    if extra:
        headers.update(extra)
    return headers


def upload(owner_id, extension, content):
    """Store bytes under ``owner_id/<uuid>.<ext>`` and return the storage path."""
    path = f'{owner_id}/{uuid.uuid4()}.{extension}'
    url = f'{_project_url()}/storage/v1/object/{BUCKET}/{path}'
    response = requests.post(url, data=content, headers=_headers({
        'Content-Type': 'application/octet-stream',
        'x-upsert': 'true',
    }), timeout=30)
    if response.status_code >= 400:
        raise RuntimeError(f'Storage upload failed: {response.status_code} {response.text[:200]}')
    return path


def create_signed_url(path, expires=SIGNED_URL_TTL):
    """Return a short-lived signed URL for a stored object."""
    url = f'{_project_url()}/storage/v1/object/sign/{BUCKET}/{path}'
    response = requests.post(url, json={'expiresIn': expires}, headers=_headers(), timeout=30)
    if response.status_code >= 400:
        raise RuntimeError(f'Signing failed: {response.status_code} {response.text[:200]}')
    signed = response.json().get('signedURL', '')
    if signed.startswith('/'):
        signed = f'{_project_url()}/storage/v1{signed}'
    return signed


def download(path):
    """Return the raw bytes of a stored object."""
    url = f'{_project_url()}/storage/v1/object/{BUCKET}/{path}'
    response = requests.get(url, headers=_headers(), timeout=30)
    if response.status_code >= 400:
        raise RuntimeError(f'Storage download failed: {response.status_code} {response.text[:200]}')
    return response.content


def delete(path):
    """Best-effort delete of a stored object."""
    url = f'{_project_url()}/storage/v1/object/{BUCKET}/{path}'
    response = requests.delete(url, headers=_headers(), timeout=30)
    if response.status_code >= 400 and response.status_code != 404:
        raise RuntimeError(f'Storage delete failed: {response.status_code} {response.text[:200]}')
