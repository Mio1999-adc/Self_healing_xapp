"""Independent service quality evidence; never infer loss from unrelated counters."""
from data_pipeline.features.temporal import counter_rate


def observed_counter_rate(previous,current):
    """A rate is unavailable on identity change, counter reset or unknown values."""
    before=previous.get('runtime_id');after=current.get('runtime_id')
    if not before or not after:return {'rate':None,'status':'INSUFFICIENT_DATA','reason':'missing_runtime_id'}
    if before!=after:return {'rate':None,'status':'INSUFFICIENT_DATA','reason':'runtime_changed'}
    try:result=counter_rate((previous['timestamp'],previous['value']),(current['timestamp'],current['value']))
    except (KeyError,ValueError):return {'rate':None,'status':'INVALID_INPUT'}
    return {'rate':result['value'],'status':'AVAILABLE' if result['available'] else 'INSUFFICIENT_DATA','reason':result['reason']}


def message_loss(expected_ids,received_ids):
    """Use common message identity lineage only; duplicate delivery is separate."""
    if expected_ids is None or received_ids is None:return {'status':'INSUFFICIENT_DATA','loss':None}
    expected=list(expected_ids);received=list(received_ids)
    if len(set(expected))!=len(expected):raise ValueError('Expected lineage contains duplicates')
    if set(received)-set(expected):raise ValueError('Received lineage contains unexpected identities')
    lost=set(expected)-set(received)
    return {'status':'AVAILABLE' if expected else 'INSUFFICIENT_DATA','expected':len(expected),'unique_received':len(set(received)),
            'lost':len(lost),'duplicates':len(received)-len(set(received)), 'loss':len(lost)/len(expected) if expected else None}


def latency_observations(records,kind):
    allowed=('processing','queueing','communication','end_to_end','output_age','interarrival')
    if kind not in allowed:raise ValueError('Latency type must be explicit')
    samples=[r['seconds'] for r in records if r.get('kind')==kind and r.get('valid',True)]
    return {'kind':kind,'unit':'seconds','samples':samples,'status':'AVAILABLE' if samples else 'INSUFFICIENT_DATA'}
