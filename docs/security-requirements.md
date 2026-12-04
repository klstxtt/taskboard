# TaskBoard security requirements

The five threats with the highest risk in [threat-model.md](threat-model.md), turned into
requirements that can be tested. Chapters refer to the OWASP Application Security
Verification Standard (ASVS) 5.0.

| Requirement | Threat | Risk | ASVS 5.0 | Verified by |
|-------------|--------|------|----------|-------------|
| SR-1 | T1 | 9 | V6 Authentication | `tests/test_auth.py` |
| SR-2 | T2 | 9 | V8 Authorization | not yet |
| SR-3 | T3 | 9 | V2 Validation and Business Logic | not yet |
| SR-4 | T4 | 6 | V13 Configuration | manual review |
| SR-5 | T5 | 6 | V16 Security Logging and Error Handling | not yet |

## SR-1 · Every /tasks request is authenticated

- Threat: T1 (spoofing, risk 9)
- Requirement: The API rejects every request to `/tasks` that does not carry a valid API key
  in the `X-API-Key` header, with status 401. If no key is configured on the server,
  the API rejects every request to `/tasks` with status 503. `GET /health` stays public.
- ASVS 5.0: V6 Authentication
- Verified by: `tests/test_auth.py` (5 tests, run in CI on every pull request)
- Abuse story: As an anonymous attacker, I send `GET /tasks` without any key
  so that I can read every task. Expected result: 401, no data.

## SR-2 · A caller only reaches their own tasks

- Threat: T2 (elevation of privilege, risk 9)
- Requirement: Every task records the identity of the caller who created it. `GET`, `PATCH`
  and `DELETE` on `/tasks/{task_id}` return 404 when the task belongs to another caller,
  and `GET /tasks` lists only the caller's own tasks.
- ASVS 5.0: V8 Authorization
- Verified by: not yet (planned for a later session: it needs per-user identities, the
  single shared API key of SR-1 cannot tell callers apart)
- Abuse story: As an authenticated user, I send `DELETE /tasks/1`, `DELETE /tasks/2`, …
  with my own key so that I can destroy the tasks of every other user.
  Expected result: 404 for each task that is not mine, and the tasks are still there.

## SR-3 · Task creation is bounded

- Threat: T3 (denial of service, risk 9)
- Requirement: The API accepts at most 60 requests per minute per API key and answers
  429 with a `Retry-After` header beyond that. The store holds at most 10 000 tasks:
  when it is full, `POST /tasks` returns 507 and creates nothing.
- ASVS 5.0: V2 Validation and Business Logic
- Verified by: not yet (planned for a later session)
- Abuse story: As a client with a valid key, I loop `POST /tasks` as fast as I can
  so that the process runs out of memory and the service goes down for everyone.
  Expected result: 429 from the 61st request of the minute, memory use stays bounded.

## SR-4 · The pipeline runs with least privilege

- Threat: T4 (information disclosure, risk 6)
- Requirement: `.github/workflows/ci.yml` grants `permissions: contents: read` at the top
  level and no job asks for a write permission; every `actions/checkout` step sets
  `persist-credentials: false`; every action is referenced by a full 40-character commit
  SHA. A pull request that changes a file under `.github/` is merged only after approval
  by the other pair member.
- ASVS 5.0: V13 Configuration
- Verified by: manual review (review of every pull request that touches `.github/`)
- Abuse story: As a contributor, I open a pull request that adds `permissions: write-all`
  and a `run:` step printing the token so that I can steal `GITHUB_TOKEN` and push to the
  repository. Expected result: the reviewer refuses the pull request, it is never merged.

## SR-5 · Every task deletion leaves an audit trace

- Threat: T5 (repudiation, risk 6)
- Requirement: Every successful `DELETE /tasks/{task_id}` writes exactly one log line at
  level INFO with the task id and the UTC time of the deletion. The line never contains
  the value of the `X-API-Key` header.
- ASVS 5.0: V16 Security Logging and Error Handling
- Verified by: not yet (planned: bonus task "Audit log", with a test using pytest's
  `caplog` fixture)
- Abuse story: As a user with a valid key, I delete a colleague's task and then claim
  it was never there so that nobody can hold me responsible.
  Expected result: one log line with the task id and the time of the deletion.
