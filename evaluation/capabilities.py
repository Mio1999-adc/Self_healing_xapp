"""Evaluation support of current implementations, not the original papers."""
CAPABILITIES={
 'ric_rule': {'anomaly':True,'anomaly_score':True,'failure':True,'rca':True,'impact':False,'recovery_recommendation':True,'recovery_execution':False,'gradient_training':False,'incremental':True,'implementation':'research-defined'},
 'microrca': {'anomaly':False,'anomaly_score':False,'failure':False,'rca':True,'impact':False,'recovery_recommendation':False,'recovery_execution':False,'gradient_training':False,'incremental':False,'implementation':'inspired approximation'},
 'baro': {'anomaly':True,'anomaly_score':False,'failure':False,'rca':True,'impact':False,'recovery_recommendation':False,'recovery_execution':False,'gradient_training':False,'incremental':True,'implementation':'inspired approximation'},
 'sage': {'anomaly':False,'anomaly_score':False,'failure':False,'rca':True,'impact':False,'recovery_recommendation':False,'recovery_execution':False,'gradient_training':True,'incremental':False,'implementation':'inspired approximation'},
 'proposed': {'anomaly':True,'anomaly_score':True,'failure':True,'rca':True,'impact':False,'recovery_recommendation':False,'recovery_execution':False,'gradient_training':True,'incremental':False,'implementation':'research model'} }


def capability(method,task):
    if method not in CAPABILITIES or task not in CAPABILITIES[method]:return {'status':'INVALID_INPUT'}
    enabled=CAPABILITIES[method][task]
    if not isinstance(enabled,bool):return {'status':'INVALID_INPUT'}
    return {'status':'AVAILABLE' if enabled else 'NOT_APPLICABLE','method':method,'task':task,'implementation':CAPABILITIES[method]['implementation']}
