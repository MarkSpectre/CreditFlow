from django.db import migrations, models
import django.db.models.deletion


LEGACY_AUDIENCE = {'officer': 'UNDERWRITER', 'owner': 'OWNER', 'both': 'BOTH'}


def normalize(apps, schema_editor):
    for model_name in ('PolicyDocument', 'PolicyChunk'):
        model = apps.get_model('analytics', model_name)
        for row in model.objects.all():
            if row.audience in LEGACY_AUDIENCE:
                row.audience = LEGACY_AUDIENCE[row.audience]
            if model_name == 'PolicyDocument':
                row.status = 'ACTIVE'  # existing documents remain platform-wide
            row.save(update_fields=['audience'] if model_name == 'PolicyChunk' else ['audience', 'status'])


class Migration(migrations.Migration):
    dependencies = [('analytics', '0020_consentrecord')]

    operations = [
        migrations.AddField(
            model_name='policydocument',
            name='bank',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                related_name='policy_documents', to='authentication.bank',
            ),
        ),
        migrations.AddField(
            model_name='policydocument',
            name='effective_from',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='policydocument',
            name='effective_to',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='policydocument',
            name='status',
            field=models.CharField(
                choices=[('ACTIVE', 'Active'), ('INACTIVE', 'Inactive'), ('DRAFT', 'Draft')],
                default='ACTIVE', max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name='policydocument',
            name='audience',
            field=models.CharField(
                choices=[('UNDERWRITER', 'Underwriter'), ('OWNER', 'Owner'), ('BOTH', 'Both')],
                default='BOTH', max_length=12,
            ),
        ),
        migrations.AlterField(
            model_name='policydocument',
            name='version',
            field=models.CharField(default='1.0', max_length=40),
        ),
        migrations.AlterField(
            model_name='policychunk',
            name='audience',
            field=models.CharField(
                choices=[('UNDERWRITER', 'Underwriter'), ('OWNER', 'Owner'), ('BOTH', 'Both')],
                default='BOTH', max_length=12,
            ),
        ),
        migrations.RemoveConstraint(
            model_name='policydocument', name='unique_policy_document_version',
        ),
        migrations.AddConstraint(
            model_name='policydocument',
            constraint=models.UniqueConstraint(
                fields=('bank', 'source', 'version', 'title'),
                name='unique_policy_document_scope',
            ),
        ),
        migrations.AddIndex(
            model_name='policydocument',
            index=models.Index(fields=['bank', 'status'], name='policy_doc_scope_idx'),
        ),
        migrations.RunPython(normalize, migrations.RunPython.noop),
    ]
