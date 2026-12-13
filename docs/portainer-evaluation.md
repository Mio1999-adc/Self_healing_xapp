# Portainer evaluation

The observed Docker Engine is 29.1.3. Portainer's official documentation says
Docker 29.0 introduced an incompatibility affecting versions before CE
2.33.5 LTS / 2.36.0 STS for Docker Standalone environments:
https://docs.portainer.io/faqs/known-issues/environments-not-loading-with-docker-engine-29.0.0
This does not by itself prove compatibility of a particular release with this
host's Swarm. Verify the selected pinned image and actual environment before
claiming it works.

Portainer documents connecting a local Swarm directly via the Docker socket:
https://docs.portainer.io/admin/environments/add/swarm/socket
The regular official Swarm installation creates an agent; that is not needed
for the proposed single-node socket approach but the actual behavior must be
verified. A Portainer container with access to the Docker socket has extensive
control over this host, including workloads outside this research stack. A
read-only socket bind is not an authorization boundary.

No Portainer instance was deployed by this evaluation. A deployment must first
pass the host safety check, use a pinned compatible image, bind management to
localhost, persist its data, and complete administrator initialization with
strong credentials. The official setup documentation states uninitialized
instances time out for security; plan initialization when the administrator is
available: https://docs.portainer.io/faqs/installing/your-portainer-instance-has-timed-out-for-security-purposes-error-fix

As of 2026-12-11, Portainer's release page identifies 2.45.5 LTS and its
security advisory identifies that version as a fix for an agent-related
access-control issue. This is a candidate, not a deployment or a claim that
it has been tested on this host:
https://github.com/portainer/portainer/releases/tag/2.45.5
https://github.com/portainer/portainer/security/advisories/GHSA-q8v7-xjw4-56xh

On 2026-12-11, after a 65-second host check returned SAFE, the pinned
2.45.5 image was started using `infrastructure/portainer/compose.yaml`.
The HTTPS listener is bound to 127.0.0.1:9443 and `/api/status` reported
2.45.5. Administrator initialization and connection to the actual Swarm are
separate acceptance steps and must be verified; starting the container alone
does not establish them. The container has privileged Docker socket access.

The initial administrator check returned “no administrator account found” after
the first setup attempt. Portainer 2.45.5 displays a setup token in container
logs; the user must enter it locally along with administrator credentials. Do not
copy the token into evidence or documentation.

The administrator was initialized successfully on 2026-12-11; the local
administrator check returned HTTP 204. The user confirmed seeing the research
services in the Portainer local environment. This is user-reported GUI
verification; a controlled Portainer-originated service operation, external
change detection, and complete management acceptance have not been verified.
