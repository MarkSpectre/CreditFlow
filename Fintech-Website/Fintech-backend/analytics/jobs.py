"""Background task helpers for long-running AI and parsing work."""
import base64
import time
from importlib import import_module

from django.utils import timezone
from django_q.tasks import async_task

from .models import Job


def enqueue_job(user, job_type, task_path, *args, **kwargs):
    """Create a Job row and hand the work to the django-q ORM broker."""
    job = Job.objects.create(user=user, type=job_type)
    async_task('analytics.jobs.run_job', job.pk, task_path, list(args), kwargs)
    return job


def run_job(job_id, task_path, args=None, kwargs=None):
    """Execute one task and mirror its outcome onto the Job row."""
    job = Job.objects.get(pk=job_id)
    job.status = 'STARTED'
    job.save(update_fields=['status'])
    try:
        module_name, func_name = task_path.rsplit('.', 1)
        result = getattr(import_module(module_name), func_name)(
            *(args or []), **(kwargs or {})
        )
    except Exception as exc:
        job.status, job.error, job.result = 'FAILED', str(exc), {}
    else:
        job.status, job.error = 'SUCCESS', ''
        job.result = result if isinstance(result, dict) else {'value': result}
    job.finished_at = timezone.now()
    job.save(update_fields=['status', 'result', 'error', 'finished_at'])
    return job.status


def memo_task(application_id, user_id, audience, path):
    from .explanation_service import audit_ai_request, generate_and_save

    started = time.monotonic()
    memo = generate_and_save(application_id, user_id, audience)
    audit_ai_request(
        user_id, path, 'en-IN', application_id, {'application_id': application_id},
        {'memo_fields': list(memo)}, (time.monotonic() - started) * 1000, 'success',
    )
    return memo


def translation_task(application_id, user_id, audience, language, path):
    from .explanation_service import audit_ai_request, localize_memo, save_localized_memo

    started = time.monotonic()
    result = localize_memo(application_id, language)
    save_localized_memo(application_id, user_id, audience, result)
    audit_ai_request(
        user_id, path, language, application_id, {'application_id': application_id},
        {'warning': result['warning'], 'fidelity': result['fidelity']},
        (time.monotonic() - started) * 1000, 'success',
    )
    return result


def audio_task(application_id, user_id, language, path):
    from .explanation_service import audit_ai_request, localize_memo, synthesize_cached

    started = time.monotonic()
    localized = localize_memo(application_id, language)
    text = ' '.join([localized['memo']['decision_summary']] + localized['memo']['improvement_tips'])
    audio = synthesize_cached(application_id, language, text)
    audit_ai_request(
        user_id, path, language, application_id, {'application_id': application_id},
        {'warning': localized['warning'], 'fidelity': localized['fidelity']},
        (time.monotonic() - started) * 1000, 'success',
    )
    # WAV bytes cannot go into a JSONB result; the UI decodes this back to audio.
    return {
        'audio_base64': base64.b64encode(audio).decode('ascii'),
        'content_type': 'audio/wav',
    }


def policy_ingest_task(document_id):
    """Chunk and embed an uploaded policy document in the worker process."""
    from django.contrib.auth.models import User

    from .models import PolicyDocument
    from .notifications import notify_users
    from .policy_ingest import ingest_document

    result = ingest_document(document_id)
    document = PolicyDocument.objects.filter(pk=document_id).first()
    if document:
        admins = (User.objects.filter(profile__role='BANK_ADMIN', profile__bank=document.bank)
                  if document.bank_id else User.objects.filter(profile__role='PLATFORM_ADMIN'))
        notify_users(
            admins, 'POLICY_UPLOAD', 'Policy upload finished',
            f'“{document.title}” is ready for use.', 'PolicyDocument', document_id,
            '/bank-admin/policies' if document.bank_id else '/platform-admin/policies',
        )
    return result


def document_task(document_id, user_id, path):
    from django.contrib.auth.models import User
    from documents.pipeline import process_document
    from .consent import has_consent
    from .explanation_service import audit_ai_request
    from .notifications import notify_owner_event

    owner = User.objects.get(pk=user_id)
    if not has_consent(owner, 'DOCUMENT_AI'):
        raise RuntimeError('AI document processing consent is required.')
    started = time.monotonic()
    result = process_document(document_id)
    notify_owner_event(
        owner, 'DOCUMENT_PARSED', 'Document processing finished',
        'Your uploaded document has been processed.', '/dashboard/documents',
        entity='Document', entity_id=document_id,
        email_body='Your uploaded document has been processed.',
    )
    audit_ai_request(
        user_id, path, '', None, {'document_id': document_id}, {},
        (time.monotonic() - started) * 1000, 'success',
    )
    return result
