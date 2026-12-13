"""Validate individual observations without changing or imputing their values."""
from datetime import datetime
import math


def validate_observation(record, catalog, known_components):
    """Return errors for a single metric observation; unknown values remain missing."""
    errors = []
    if not isinstance(record, dict):
        return ['record_not_object']
    metric = record.get('metric')
    definition = catalog.get(metric) if isinstance(metric, str) else None
    if not definition:
        errors.append('unknown_metric')
    if record.get('component_id') not in known_components:
        errors.append('unknown_component')
    if not record.get('runtime_id'):
        errors.append('missing_runtime_identity')
    try:
        timestamp = datetime.fromisoformat(record.get('timestamp', '').replace('Z', '+00:00'))
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            errors.append('timestamp_missing_timezone')
    except (TypeError, ValueError, AttributeError):
        errors.append('invalid_timestamp')
    if definition and record.get('unit') != definition.get('unit'):
        errors.append('unit_mismatch')
    value = record.get('value')
    if value is None:
        if not record.get('missing_reason'):
            errors.append('missing_reason_required')
    elif isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        errors.append('invalid_numeric_value')
    return errors


def align_observations(records, start, end):
    """Select observations in a half-open time window without imputing missing data.

    Timestamp strings are preserved. Invalid, naive and out-of-order records are
    reported; no observations are silently assigned to another time window.
    """
    if start.tzinfo is None or end.tzinfo is None or start >= end:
        raise ValueError('A valid timezone-aware half-open window is required')
    selected, rejected, previous = [], [], None
    for record in records:
        try:
            value = datetime.fromisoformat(record['timestamp'].replace('Z', '+00:00'))
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError('naive timestamp')
        except (ValueError, KeyError, TypeError, AttributeError):
            rejected.append({'record': record, 'reason': 'invalid_timestamp'})
            continue
        if previous is not None and value < previous:
            rejected.append({'record': record, 'reason': 'out_of_order'})
            continue
        previous = value
        if start <= value < end:
            selected.append(record)
    return {'records': selected, 'rejected': rejected, 'alignment': 'half_open_window_no_imputation'}


def quality_summary(records, catalog, known_components, expected_samples=None):
    """Summarize a bounded batch. Callers must define expected sample counts."""
    if expected_samples is not None and (isinstance(expected_samples, bool) or
                                         not isinstance(expected_samples, int) or expected_samples < 0):
        raise ValueError('Expected sample count must be a nonnegative integer')
    counts, seen, duplicates, valid, missing = {}, set(), 0, 0, 0
    for record in records:
        errors = validate_observation(record, catalog, known_components)
        for error in errors:
            counts[error] = counts.get(error, 0) + 1
        if not errors:
            valid += 1
        if isinstance(record, dict):
            if record.get('value') is None:
                missing += 1
            identity = tuple(record.get(key) for key in ('component_id', 'runtime_id', 'metric', 'timestamp'))
            if all(isinstance(value, str) and value for value in identity):
                if identity in seen:
                    duplicates += 1
                seen.add(identity)
    return {'observed_records': len(records), 'valid_records': valid,
            'records_with_missing_values': missing, 'duplicate_records': duplicates,
            'validation_errors': counts, 'expected_samples': expected_samples,
            'unobserved_samples': max(0, expected_samples - len(seen)) if expected_samples is not None else None,
            'expectation_note': 'Expected count is supplied by the caller; it is not inferred from runtime.'}
