---
description: The system-maintainer's daily health check. Daily 05:20 in your time zone (config/company.json csm.timezone), before the scan.
---
Call the **system-maintainer** agent and give it today's date. When it returns, print its report path and its one line for the digest. If it fixed anything it will have pushed a branch named maintainer/<date>; open a pull request for that branch if this session can, and never merge it.
