from sqlalchemy import Column, ForeignKey, Integer, String
from app.database import Base


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    student_number = Column(String(20), unique=True, index=True, nullable=False)
    faculty = Column(String(150), nullable=False)
    major = Column(String(150), nullable=False)
    class_year = Column(Integer, nullable=False, default=1, server_default="1")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, index=True, nullable=False)
    role = Column(String(30), nullable=False, default="student")
    student_number = Column(String(20), nullable=True)
    # VULNERABLE (HW3): weak password storage (unsalted SHA-256)
    password_hash = Column(String(256), nullable=False)


class GradeRecord(Base):
    __tablename__ = "grade_records"

    id = Column(Integer, primary_key=True, index=True)
    student_number = Column(String(20), ForeignKey("students.student_number"), nullable=False)
    course_code = Column(String(30), nullable=False)
    score = Column(Integer, nullable=False)