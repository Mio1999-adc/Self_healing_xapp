.PHONY: preflight reference-up reference-restore reference-verify kpi-build kpi-up kpi-logs kpi-down ran-start test ric-kubernetes-deploy ric-kubernetes-pause gnb-shutdown-verify capacity-assess
preflight:
	./infrastructure/kubernetes/bootstrap/preflight.sh
reference-up:
	./scripts/reference-up.sh
reference-restore:
	./scripts/reference-restore.sh
kpi-build:
	docker compose -f self-healing-xapps/compose.yaml build
kpi-up:
	docker compose -f self-healing-xapps/compose.yaml up -d
kpi-logs:
	docker compose -f self-healing-xapps/compose.yaml logs -f kpi-monitor
kpi-down:
	docker compose -f self-healing-xapps/compose.yaml down
test:
	python3 -m unittest discover -s tests/unit -v

ran-start:
	./scripts/start-native-gnb.sh

reference-verify:
	./scripts/verify-reference.py

ric-kubernetes-deploy:
	./scripts/deploy-kubernetes-ric.sh

ric-kubernetes-pause:
	./scripts/pause-kubernetes-ric.sh

gnb-shutdown-verify:
	./.runtime/kube-venv/bin/python ./scripts/verify-gnb-shutdown.py

capacity-assess:
	./.runtime/kube-venv/bin/python ./scripts/assess-capacity.py

.PHONY: backend-start backend-stop backend-status resource-safety
backend-start:
	./.runtime/swarm-venv/bin/python ./scripts/manage-backend.py start
backend-stop:
	./.runtime/swarm-venv/bin/python ./scripts/manage-backend.py stop
backend-status:
	./.runtime/swarm-venv/bin/python ./scripts/manage-backend.py status
resource-safety:
	./.runtime/swarm-venv/bin/python ./scripts/check-resource-safety.py
