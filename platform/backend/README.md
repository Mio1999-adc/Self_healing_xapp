# Research management API foundation

The API currently supports read-only service and native RAN inspection,
collector status and host resource snapshots. It reuses the existing Swarm
registry, RAN manager and collector health interfaces. It also exposes the single limited management operation described below. Other
mutations, experiment sessions and a general-purpose resource gate are not available. A single resource snapshot is not a safety
assessment.

After installing requirements into the project virtual environment, start
locally from the project root:

```sh
python3 scripts/manage-backend.py start
```

The local API schema is at `http://127.0.0.1:8765/docs` when running. Do not
bind the API to a public interface: it exposes internal infrastructure status,
and only one authenticated mutation is implemented. Access to the Docker socket
remains privileged.

`operations/store.py` provides a tested SQLite operation-record foundation,
including a shared-database active-operation lock and fail-closed handling of records
interrupted by a backend restart. It is wired to the limited replacement operation described below; general
operation execution and reconciliation remain incomplete. The store must only receive sanitized operation parameters.

The static page served at `/` is a limited management preview: it requests the actual
status endpoints on demand, displays errors and stale connection status, and includes one scoped replacement control. The overview, services and pipeline views have been inspected in a browser; complete GUI acceptance remains outstanding. The
configured dependency registry distinguishes configuration from observed
availability; it does not infer root cause.

## Limited management operation

The current implementation adds one asynchronous operation: replace the
`xapp:traffic-steering:001` service. It uses a 65-second pre-operation resource
assessment, stores operation records in `.runtime/research-operations.sqlite`,
and checks for a new running task and advancing recommendation outputs. This
is a limited functional check and does not prove complete KPM event lineage.
Only one management operation may be active in the local operation database.
Docker changes made independently through Portainer are not covered by this lock.

The management API is local only. The token file is created for the current
user with mode 0600 at `.runtime/research-management-token`. To use the GUI,
read it locally with `cat .runtime/research-management-token` and enter it in
the password field. Do not paste it into chat. Supported endpoints are
`POST /api/v1/operations`, `GET /api/v1/operations`, and
`GET /api/v1/operations/{id}` with `X-Management-Token`. The POST accepts only
`{"action":"replace","target":"xapp:traffic-steering:001"}`. Other lifecycle,
recovery and experiment actions are not available. Operations interrupted by a
backend restart are marked failed and require inspection; they are not replayed.
