from celery import shared_task


@shared_task
def expire_dynamic_quotations():
    from apps.dynamic_quotation.services import expire_quotations

    return expire_quotations()


@shared_task
def expire_application_workflows():
    from apps.application_workflows.services import expire_due_workflows

    return expire_due_workflows()


@shared_task
def expire_underwriting_assessments():
    from apps.underwriting.services import expire_due_assessments

    return expire_due_assessments()
