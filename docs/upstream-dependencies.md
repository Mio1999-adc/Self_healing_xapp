# Upstream source dependencies

These existing clones are excluded from the top-level repository. Their licenses apply independently. The pinned revisions below document the desktop checkout; obtain each project from its own upstream and review its license before distribution. They are not requirements for the offline research-server pipeline.

| Project | Source | Desktop revision |
| --- | --- | --- |
| O-RAN SC RIC integration | https://github.com/srsran/oran-sc-ric.git | 621ade2 |
| E2 simulator | https://github.com/o-ran-sc/sim-e2-interface.git | 88de942 |
| Anomaly-detection xApp | https://github.com/o-ran-sc/ric-app-ad-cell.git | f1e9938 |
| KPI monitor xApp | https://github.com/o-ran-sc/ric-app-kpimon-go.git | e376816 |
| Python xApp framework | https://github.com/o-ran-sc/ric-plt-xapp-frame-py.git | 74af947 |
| srsRAN Project | https://github.com/srsran/srsRAN_Project.git | d2f4b70dda |
| srsRAN 4G | https://github.com/srsran/srsRAN_4G.git | 9d2aac7dc |
| RCAEval reference code | https://github.com/phamquiluan/RCAEval.git | 3c3e25f |

The desktop srsRAN Project checkout has a local modification in `lib/e2/procedures/e2_indication_procedure.cpp`. Its reproducible patch is preserved in `upstream-patches/srsran-e2-subscription-stop.patch`. Review and apply it only to a matching checkout. The current upstream checkout and build are not modified by this documentation.

The local KPI-monitor library contains code derived from `oran-sc-ric/xApps/python/lib`; preserve the upstream license and copyright notices in `licenses/srsran-oran-sc-ric/`. The three E2SM ASN.1 files listed under the O-RAN Adopter License Agreement in that copyright notice are excluded from the top-level Git repository; the server-side offline pipeline does not need them. Obtain those files through the upstream project only subject to its applicable terms. The local live desktop copies remain intact. Other copied upstream components and deployment configuration also require license review before any publication.
