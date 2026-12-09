# HW3 — Broken Access Control and Authentication
## 1. Vulnerable feature
- Feature: Student grade retrieval (`GET /students/grades/{grade_id}`), grade creation (`POST /students/grades`), and login authentication (`POST /students/auth/login`).
- Vulnerable location: `app/registration.py` and `app/models.py`, where `get_grade_record` returned any `grade_id` without checking record ownership or role, `create_grade_record` allowed any authenticated/header-supplied caller to create grade records without a role check, `User.password_hash` used unsalted SHA-256, and `login` had no rate limiting.
- Vulnerable revision status: Committed and tagged locally as `hw3-vulnerable`.
- Fixed revision status: Committed and tagged locally as `hw3-fixed` (to be pushed to GitHub along with `hw3-vulnerable`).
- Test environment: Localhost, isolated temporary SQLite databases, and synthetic records only.

## 2. Attacker
An authenticated low-privilege caller (such as a student account) or an unauthenticated brute-force client interacting with the student grade and login endpoints. In the vulnerable version, a student could query another student's grade record by incrementing/changing `grade_id` (e.g., from `/students/grades/123` to `/students/grades/124`), create grade records without an administrative role, and send repeated failed login requests without throttling. This exercise uses only localhost and synthetic test data.

## 3. Exploit / Reproduction
- Payloads / requests:
  - IDOR: `GET /students/grades/124` using `Authorization: Bearer tok-student-1` (belonging to student `20231001`, whereas grade `124` belongs to `20231002`).
  - Missing role check: `POST /students/grades` using `Authorization: Bearer tok-student-1` to create a grade record.
  - Missing rate limit: Repeated `POST /students/auth/login` calls with an invalid password (`wrong-password`).
- Expected result: Cross-student grade access (`GET /students/grades/124` for `tok-student-1`) and unauthorized grade creation (`POST /students/grades` for `tok-student-1`) return `403 Forbidden`, login verifies passwords via `bcrypt`, and excessive failed login attempts return `429 Too Many Requests`.
- Actual result (on `hw3-vulnerable`): `GET /students/grades/124` returned `200 OK` with student `20231002`'s grade (`test_idor_allows_student_to_read_another_students_grade`), `POST /students/grades` returned `201 Created` for a student token (`test_missing_role_check_allows_student_to_create_grade`), and 8 consecutive failed login attempts never returned `429` (`test_no_rate_limit_on_failed_login_attempts`).

## 4. Impact
Unauthorized horizontal access to other students' grade records (IDOR), unauthorized vertical/privileged grade creation due to missing role enforcement, fast unsalted SHA-256 password hashing vulnerable to offline cracking if hashes leak, and unthrottled online password guessing on login. Because this lab runs locally with synthetic records and no real user accounts, no personal data was exposed. Severity: High in a live student portal environment.

## 5. Fix
- Root cause: `get_grade_record` lacked per-request ownership/role authorization, `create_grade_record` lacked an `admin` role check, password hashing used unsalted `hashlib.sha256`, and `/students/auth/login` lacked rate limiting.
- Change:
  1. `app/registration.py`: Enforced per-request authentication and ownership/role authorization on `GET /students/grades/{grade_id}` (returning `403 Forbidden` unless `admin` or matching `student_number`) and enforced `admin`-only access on `POST /students/grades` (`403 Forbidden` otherwise).
  2. `app/registration.py` & `requirements.txt`: Replaced unsalted SHA-256 with `bcrypt` (`bcrypt.gensalt()`, `bcrypt.hashpw`, `bcrypt.checkpw`) and added `bcrypt` to `requirements.txt`.
  3. `app/registration.py`: Added a sliding-window rate limiter on `POST /students/auth/login` returning `429 Too Many Requests` after 5 failed attempts within 60 seconds.
- Defense layers: Per-request server-side ownership and role checks (`403`), `bcrypt` salted password hashing with work factor, and per-client/user login rate limiting (`429`).
- Why it works: Authorization is evaluated on every request against the authenticated token's role and `student_number` rather than trusting client-supplied identifiers or roles; `bcrypt` incorporates a per-password salt and slow work factor; rate limiting caps repeated failed authentication attempts.

## 6. Verification
- Test pattern: `tests/security/hw3_authz_auth_test.py` (`TestHW3FixedAuthzAuth`) uses `unittest.TestCase`, FastAPI's `TestClient`, and an isolated temporary SQLite database. It verifies `403` on cross-student grade access and `200` on own grade access (`test_idor_blocked_and_owner_allowed`), `403` for `student` and `201` for `admin` on `POST /students/grades` (`test_role_check_enforced_on_grade_creation`), and `401` followed by `429` on repeated failed logins (`test_bcrypt_login_and_rate_limit_enforced`) (`3 passed`).
- CI: `.github/workflows/security.yml` runs the security test suite automatically on pushes and pull requests.

## 7. Residual risk
Tokens in `ACTIVE_TOKENS` and failed-login tracking in `FAILED_LOGIN_ATTEMPTS` are stored in process memory, so they reset on restart and are not shared across multiple worker processes. A production deployment should use persistent/distributed storage (such as Redis or database-backed sessions), HTTPS in transit, and full account lockout/audit logging.

## 8. Contribution
- Sedanur Parmaksız (05200000065): solo implementation, testing, and documentation.