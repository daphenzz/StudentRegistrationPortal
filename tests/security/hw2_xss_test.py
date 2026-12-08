import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Student


class TestHW2ReflectedXSS(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self._tmpdir.name) / "hw2_test.db"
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
            db.add(
                Student(
                    first_name="Test",
                    last_name="Ogrenci",
                    student_number="20269999",
                    faculty="Faculty of Engineering",
                    major="Computer Engineering",
                    class_year=4,
                )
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

    def test_reflected_xss_payload_unescaped_on_vulnerable(self):
        payload = "<script>alert('xss')</script>"
        response = self.client.get(
            "/students/by-faculty",
            params={"faculty": payload, "format": "html"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn(payload, response.text)


if __name__ == "__main__":
    unittest.main()