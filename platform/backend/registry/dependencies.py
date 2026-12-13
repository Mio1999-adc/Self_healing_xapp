"""Configured provider-to-consumer edges, not inferred failure causes."""
EDGES = (
    ('ran:gnb:001','ric:e2term:001','e2_traffic','configs/ran/gnb-swarm.yaml'),
    ('ric:dbaas:001','ric:submgr:001','redis','infrastructure/swarm/configs/submgr.yaml'),
    ('ric:dbaas:001','ric:appmgr:001','redis','infrastructure/swarm/configs/appmgr.yaml'),
    ('ric:submgr:001','xapp:kpi-monitor:001','subscription','infrastructure/swarm/render.py'),
    ('xapp:kpi-monitor:001','xapp:anomaly-detection:001','measurement','infrastructure/swarm/render.py'),
    ('xapp:kpi-monitor:001','xapp:load-prediction:001','measurement','infrastructure/swarm/render.py'),
    ('xapp:anomaly-detection:001','xapp:traffic-steering:001','anomaly_result','infrastructure/swarm/render.py'),
    ('xapp:load-prediction:001','xapp:traffic-steering:001','prediction','infrastructure/swarm/render.py'),
)


def configured_dependencies():
    return [{'source':a,'target':b,'relation':relation,'direction':'provider_to_consumer',
             'configured':True,'observed':None,'availability':'UNKNOWN',
             'evidence_source':evidence,'observed_at':None} for a,b,relation,evidence in EDGES]
