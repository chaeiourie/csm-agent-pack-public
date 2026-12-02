---
description: (advanced) The pack's daily health check. Start it with /setup maintain.
---
Call the **system-maintainer** agent and give it today's date. When it returns, print its report path and its one line for the digest. If it fixed anything it will have pushed a branch named maintainer/<date>; open a pull request for that branch if this session can, and never merge it.
