import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import GradeRecord, Student, User
from app.registration import FAILED_LOGIN_ATTEMPTS, hash_password


class TestHW3FixedAuthzAuth(unittest.TestCase):
    def setUp(self):
        FAILED_LOGIN_ATTEMPTS.clear()
        self._tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self._tmpdir.name) / "hw3_fixed_test.db"
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
        )
        TestingSessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self.engine
        )
        Base.metadata.create_all(bind=self.engine)

        db = TestingSessionLocal()
        try:
            db.add_all(
                [
                    Student(
                        first_name="Ali",
                        last_name="Kaya",
                        student_number="20231001",
                        faculty="Faculty of Engineering",
                        major="Computer Engineering",
                        class_year=3,
                    ),
                    Student(
                        first_name="Ayse",
                        last_name="Demir",
                        student_number="20231002",
                        faculty="Faculty of Engineering",
                        major="Computer Engineering",
                        class_year=3,
                    ),
                    User(
                        username="ogr1",
                        role="student",
                        student_number="20231001",
                        password_hash=hash_password("Secret123!"),
                    ),
                    User(
                        username="admin",
                        role="admin",
                        student_number=None,
                        password_hash=hash_password("AdminPass123!"),
                    ),
                    GradeRecord(
                        id=123,
                        student_number="20231001",
                        course_code="CENG301",
                        score=85,
                    ),
                    GradeRecord(
                        id=124,
                        student_number="20231002",
                        course_code="CENG301",
                        score=95,
                    ),
                ]
            )
            db.commit()
        finally:
            db.close()

        def override_get_db():
            session = TestingSessionLocal()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()
        self._tmpdir.cleanup()

    def test_idor_blocked_and_owner_allowed(self):
        denied = self.client.get(
            "/students/grades/124",
            headers={"Authorization": "Bearer tok-student-1"},
        )
        self.assertEqual(denied.status_code, 403)

        allowed = self.client.get(
            "/students/grades/123",
            headers={"Authorization": "Bearer tok-student-1"},
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["student_number"], "20231001")

    def test_role_check_enforced_on_grade_creation(self):
        student_res = self.client.post(
            "/students/grades",
            headers={"Authorization": "Bearer tok-student-1"},
            json={"student_number": "20231002", "course_code": "CENG301", "score": 100},
        )
        self.assertEqual(student_res.status_code, 403)

        admin_res = self.client.post(
            "/students/grades",
            headers={"Authorization": "Bearer tok-admin-1"},
            json={"student_number": "20231002", "course_code": "CENG301", "score": 92},
        )
        self.assertEqual(admin_res.status_code, 201)

    def test_bcrypt_login_and_rate_limit_enforced(self):
        for _ in range(5):
            r = self.client.post(
                "/students/auth/login",
                json={"username": "ogr1", "password": "wrong-password"},
            )
            self.assertEqual(r.status_code, 401)

        limited = self.client.post(
            "/students/auth/login",
            json={"username": "ogr1", "password": "wrong-password"},
        )
        self.assertEqual(limited.status_code, 429)


if __name__ == "__main__":
    unittest.main()