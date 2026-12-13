"""Small deterministic research algorithms; no live data are invented here."""
import math
import statistics


def measurement_valid(event):
    value = event.get('measurement_value')
    return (event.get('schema_version') == '1.0' and bool(event.get('event_id'))
            and bool(event.get('measurement_name')) and event.get('valid') is True
            and not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value))


def analysis_result_valid(event, component):
    """Check the shared part of an anomaly or prediction result contract."""
    return (isinstance(event, dict) and event.get('schema_version') == '1.0'
            and isinstance(event.get('result_id'), str) and bool(event['result_id'])
            and isinstance(event.get('source_measurement_event_id'), str)
            and bool(event['source_measurement_event_id'])
            and isinstance(event.get('measurement_name'), str) and bool(event['measurement_name'])
            and isinstance(event.get('processed_at'), str)
            and isinstance(event.get('valid'), bool)
            and event.get('source_component_id') == component)


def anomaly(value, history, minimum=5, threshold=3.0):
    if len(history) < minimum:
        return {'decision': 'INSUFFICIENT_DATA', 'valid': False,
                'baseline_value': None, 'anomaly_score': None}
    mean = statistics.fmean(history)
    deviation = statistics.pstdev(history)
    score = abs(value - mean) / deviation if deviation else (0.0 if value == mean else None)
    abnormal = value != mean if deviation == 0 else score >= threshold
    return {'decision': 'KPI_ANOMALY' if abnormal else 'NORMAL', 'valid': True,
            'baseline_value': mean, 'anomaly_score': score,
            'zero_variance_deviation': bool(deviation == 0 and abnormal)}


def predict(history, minimum=5):
    if len(history) < minimum:
        return {'valid': False, 'predicted_value': None}
    return {'valid': True, 'predicted_value': statistics.fmean(history)}


def steering(anomaly_result, prediction):
    if not anomaly_result.get('valid') or not prediction.get('valid'):
        return {'decision': 'INSUFFICIENT_DATA', 'valid': False,
                'reason': 'Upstream result requires more valid measurements.'}
    return {'decision': 'NO_ACTION', 'valid': True,
            'reason': 'No verified destination cell or supported E2 control is available.'}
