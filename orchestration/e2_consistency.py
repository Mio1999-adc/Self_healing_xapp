"""Classify independent E2 observations without declaring a protocol cause."""
from datetime import datetime, timezone


def evaluate(node_state, registration_present, subscriptions, collector, now=None, max_age_seconds=10):
    """Distinguish contradictory evidence from verified control/data-plane readiness.

    Subscription REST IDs and indication IDs are separate namespaces. This
    function only checks the explicitly supplied inventory and freshness; it
    cannot establish current SCTP identity or subscription ownership.
    """
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or max_age_seconds<=0:raise ValueError('aware time and positive age required')
    last=collector.get('last_indication_at') if isinstance(collector,dict) else None
    age=None
    if last:
        try:
            t=datetime.fromisoformat(last.replace('Z','+00:00'))
            if t.tzinfo is not None:age=(now-t).total_seconds()
        except (TypeError,ValueError,AttributeError):pass
    fresh=age is not None and 0<=age<=max_age_seconds
    count=len(subscriptions) if isinstance(subscriptions,list) else None
    facts={'node_state':node_state,'registration_present':registration_present,
           'subscription_count':count,'collector_subscription_state':collector.get('subscription_state') if isinstance(collector,dict) else None,
           'fresh_indication':fresh,'indication_age_seconds':age}
    control_disconnected=(node_state=='DISCONNECTED' or registration_present is False or count==0)
    if control_disconnected and fresh:state='INCONSISTENT'
    elif node_state=='CONNECTED' and registration_present is True and count==1 and fresh and facts['collector_subscription_state']=='active':state='CONSISTENT_OBSERVED'
    else:state='UNVERIFIED'
    return {'state':state,'observations':facts,
            'limitations':'This snapshot does not prove SCTP identity, subscription ownership or the cause of inconsistencies.'}
