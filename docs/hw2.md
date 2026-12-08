# HW2 — Reflected Cross-Site Scripting (XSS)
## 1. Vulnerable feature
- Feature: Student portal HTML faculty view (`GET /students/by-faculty?format=html`) and session preference endpoint (`POST /students/session-preference`).
- Vulnerable location: `app/registration.py`, function `get_students_by_faculty`, interpolated the request's `faculty` query parameter directly into an HTML `<h1>` string when `format=html` was requested.
- Vulnerable revision status: Committed and tagged locally as `hw2-vulnerable`.
- Fixed revision status: Committed and tagged locally as `hw2-fixed` (to be pushed to GitHub along with `hw2-vulnerable`).
- Test environment: Localhost, isolated temporary SQLite databases, and synthetic student records only.

## 2. Attacker
An unauthenticated caller or remote attacker who crafts a malicious link pointing to the student portal's HTML faculty view (`GET /students/by-faculty?faculty=<payload>&format=html`). In the vulnerable version, user-controlled `faculty` input was concatenated directly into the HTML response without context-aware encoding, allowing the victim's browser to parse and execute injected JavaScript in the origin of the application. The caller's goal is to execute arbitrary script in a user's browser session (e.g., DOM manipulation or reading non-HttpOnly cookies); this exercise uses only localhost and synthetic test data.

## 3. Exploit / Reproduction
- Payload: `<script>alert('xss')</script>`
- Request: `GET /students/by-faculty?faculty=%3Cscript%3Ealert(%27xss%27)%3C/script%3E&format=html`
- Expected result: The `faculty` value is rendered strictly as inert text (`&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;`), no executable `<script>` element appears in the DOM, and security response headers (`Content-Security-Policy`) restrict inline script execution.
- Actual result (on `hw2-vulnerable`): The HTTP `200 OK` `text/html` response contained the raw unescaped payload `<h1>Fakülte Sonuçları: <script>alert('xss')</script></h1>`, verified by the initial vulnerable test run (`test_reflected_xss_payload_unescaped_on_vulnerable`).

## 4. Impact
Arbitrary JavaScript execution in the context of the victim's browser session upon visiting a crafted link. In a production deployment, this could enable unauthorized actions on behalf of the user, UI spoofing, or theft of client-accessible tokens/cookies. Because this lab runs locally with synthetic records and no real user accounts, no personal data was exposed. Severity: Medium–High in a live student portal environment.

## 5. Fix
- Root cause: Untrusted query input (`faculty`) and database string fields were interpolated directly into an `HTMLResponse` body without HTML entity encoding, and the application lacked a `Content-Security-Policy` header and hardened cookie attributes.
- Change:
  1. `app/registration.py`: Escaped `faculty` and all student record fields (`first_name`, `last_name`, `student_number`, `major`) using `html.escape(..., quote=True)` before constructing the HTML response.
  2. `app/main.py`: Added an HTTP middleware that attaches a restrictive `Content-Security-Policy` header (`default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'`) to all responses.
  3. `app/registration.py`: Configured the `ui_theme` cookie on `POST /students/session-preference` with `httponly=True` and `samesite="lax"` flags.
- Defense layers: Context-aware HTML output encoding (primary control), Content-Security-Policy header (defense-in-depth against inline script execution), and `HttpOnly` + `SameSite=Lax` cookie flags (session/cookie protection). No input blacklist or regex filtering was used.
- Why it works: HTML entity encoding ensures browser parsers treat `<`, `>`, `&`, `"`, and `'` as character data rather than markup or script tags; CSP blocks inline scripts even if injection were ever introduced; `HttpOnly` prevents `document.cookie` access from JavaScript while `SameSite=Lax` mitigates cross-site request forgery.

## 6. Verification
- Test pattern: `tests/security/hw2_xss_test.py` uses `unittest.TestCase` with FastAPI's `TestClient` and an isolated temporary SQLite database. On `hw2-fixed`, `test_reflected_xss_payload_is_escaped_and_headers_enforced` verifies that `<script>alert('xss')</script>` is absent in raw form, present in escaped form (`&lt;script&gt;...`), and accompanied by `Content-Security-Policy` (`default-src 'self'`, `script-src 'self'`), while `test_cookie_has_httponly_and_samesite_flags` verifies `HttpOnly` and `SameSite=Lax` in `Set-Cookie` (`2 passed`).
- CI: `.github/workflows/security.yml` runs the security test suite automatically on pushes and pull requests. *(Note: ensure the discovery pattern in `security.yml` includes `hw*_*.py` so `hw1_sql_injection_test.py` and `hw2_xss_test.py` both execute in GitHub Actions.)*

## 7. Residual risk
The API endpoints remain unauthenticated and lack role-based authorization checks, and the `ui_theme` cookie does not set the `Secure` attribute because local testing runs over plain HTTP (`localhost`). A production deployment must enforce HTTPS with `Secure` cookies, add authentication and authorization controls, and avoid hand-concatenated HTML strings in favor of auto-escaping template engines (e.g., Jinja2).

## 8. Contribution
- Sedanur Parmaksız (05200000065): solo implementation, testing, and documentation.