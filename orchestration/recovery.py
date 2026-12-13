"""Minimal fallback for an explicitly initiated E2 recovery."""


def restore_after_failed_recovery(manager, ran, *, e2term_update_attempted, ran_was_running):
    """Attempt to restore prior desired availability; do not retry recovery."""
    errors=[]
    if e2term_update_attempted:
        try:
            spec=manager.inspect_service('ricresearch_e2term')['Spec']
            if spec['Mode']['Replicated']['Replicas']==0:
                manager.scale_service('ricresearch_e2term',1)
        except Exception as exc:
            errors.append('E2Term replica restore: '+type(exc).__name__)
    if ran_was_running:
        try:
            if not ran.status(): ran.start()
        except Exception as exc:
            errors.append('gNB restart: '+type(exc).__name__)
    return errors
