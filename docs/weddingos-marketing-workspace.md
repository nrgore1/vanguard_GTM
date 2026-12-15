# WeddingOS marketing workspace

Vanguard is the system of record for assigned marketing work and reported campaign results. AgentVire displays read-only results by product and company.

In an approved environment, an administrator creates the seat via **Admin → Users
→ Add user → WeddingOS partner / marketing lead**. Use the person's confirmed
work email and hand off the initial password privately. Assign only approved
WeddingOS tasks, campaigns and partner follow-ups using their assignee or owner.
The workspace does not send outreach or grant access to the general portfolio
API, even when a user visits an old portfolio URL directly.

The personal dashboard updates status and notes on assigned tasks and logs
observed results on owned campaigns. Partner follow-ups are read-only. Portfolio
admins retain responsibility for assigning work and publishing campaigns.
Do not deploy this branch over a live image until the live release and its
server-only changes have been inventoried and reconciled with upstream.

Recovery: before rolling back to a version predating the scope checks, disable
every scoped seat and verify it cannot sign in. Older builds would treat active
scoped seats as general users. Retain the scope column and audit records during a
code rollback; do not downgrade their grants to portfolio access.
