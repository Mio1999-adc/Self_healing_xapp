"""Conservative public-benchmark label compatibility; retain original labels."""


def map_rcaeval_fault(original):
    # The benchmark annotation identifies injected stress, not measured impact.
    table = {
        'cpu': ('CPU_OVERLOAD', 'conditional', 'CPU stress is annotated; overload must be independently verified.'),
        'mem': ('MEMORY_EXHAUSTION', 'conditional', 'Memory stress does not alone establish exhaustion.'),
        'delay': ('LATENCY_DEGRADATION', 'conditional', 'Network delay is annotated; achieved impact must be verified.'),
        'loss': (None, 'ambiguous', 'Packet loss does not alone establish dependency failure.'),
        'socket': (None, 'ambiguous', 'Socket fault semantics require case-level review.'),
        'disk': (None, 'outside_scope', 'Disk fault has no direct target category.'),
    }
    mapped, status, reason = table.get(original, (None, 'unsupported', 'No validated mapping for this source label.'))
    return {'original': original, 'mapped': mapped, 'compatibility': status, 'reason': reason}
