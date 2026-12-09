import html
import time
from collections import defaultdict, deque
from typing import Deque, Dict, List, Optional, Union

import bcrypt
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import GradeRecord, Student, User
from app.schemas import StudentCreate, StudentResponse

router = APIRouter(prefix="/students", tags=["Students"])

# Bellek içi oturum eşlemesi (lab amaçlı)
ACTIVE_TOKENS: Dict[str, dict] = {
    "tok-student-1": {"username": "ogr1", "role": "student", "student_number": "20231001"},
    "tok-student-2": {"username": "ogr2", "role": "student", "student_number": "20231002"},
    "tok-admin-1": {"username": "admin", "role": "admin", "student_number": None},
}

# Rate limit ayarları: 60 saniyelik pencerede en fazla 5 başarısız deneme
RATE_LIMIT_WINDOW_SECONDS = 60.0
RATE_LIMIT_MAX_ATTEMPTS = 5
FAILED_LOGIN_ATTEMPTS: Dict[str, Deque[float]] = defaultdict(deque)


class LoginRequest(BaseModel):
    username: str
    password: str


class GradeCreateRequest(BaseModel):
    student_number: str
    course_code: str
    score: int


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def _client_rate_key(request: Request, username: str) -> str:
    client_ip = request.client.host if request.client else "unknown"
    return f"{client_ip}:{username.lower().strip()}"


def _check_rate_limit(key: str, now: float) -> None:
    attempts = FAILED_LOGIN_ATTEMPTS[key]
    while attempts and (now - attempts[0]) > RATE_LIMIT_WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= RATE_LIMIT_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Çok fazla başarısız giriş denemesi. Lütfen daha sonra tekrar deneyin.",
        )


def _record_failed_login(key: str, now: float) -> None:
    attempts = FAILED_LOGIN_ATTEMPTS[key]
    while attempts and (now - attempts[0]) > RATE_LIMIT_WINDOW_SECONDS:
        attempts.popleft()
    attempts.append(now)


def _get_authenticated_user(authorization: Optional[str]) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kimlik doğrulaması gerekli.",
        )
    token = authorization.removeprefix("Bearer ").strip()
    user = ACTIVE_TOKENS.get(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz veya süresi dolmuş oturum belirteci.",
        )
    return user


@router.post("/auth/login")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    now = time.monotonic()
    rate_key = _client_rate_key(request, payload.username)
    _check_rate_limit(rate_key, now)

    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        _record_failed_login(rate_key, now)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz kullanıcı adı veya parola.",
        )

    FAILED_LOGIN_ATTEMPTS.pop(rate_key, None)
    token = f"session-{user.username}-{int(time.time() * 1000)}"
    ACTIVE_TOKENS[token] = {
        "username": user.username,
        "role": user.role,
        "student_number": user.student_number,
    }
    return {"access_token": token, "token_type": "bearer", "role": user.role}


@router.get("/grades/{grade_id}")
def get_grade_record(
    grade_id: int,
    db: Session = Depends(get_db),
    authorization: Optional[str] = Header(default=None),
):
    current_user = _get_authenticated_user(authorization)
    grade = db.query(GradeRecord).filter(GradeRecord.id == grade_id).first()
    if not grade:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not kaydı bulunamadı.",
        )

    is_admin = current_user.get("role") == "admin"
    is_owner = (
        current_user.get("role") == "student"
        and current_user.get("student_number") == grade.student_number
    )
    if not (is_admin or is_owner):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu not kaydına erişim yetkiniz yok.",
        )

    return {
        "id": grade.id,
        "student_number": grade.student_number,
        "course_code": grade.course_code,
        "score": grade.score,
    }


@router.post("/grades", status_code=status.HTTP_201_CREATED)
def create_grade_record(
    payload: GradeCreateRequest,
    db: Session = Depends(get_db),
    authorization: Optional[str] = Header(default=None),
):
    current_user = _get_authenticated_user(authorization)
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not kaydı oluşturmak için yetkili rolü gerekli.",
        )

    grade = GradeRecord(
        student_number=payload.student_number,
        course_code=payload.course_code,
        score=payload.score,
    )
    db.add(grade)
    db.commit()
    db.refresh(grade)
    return {
        "id": grade.id,
        "student_number": grade.student_number,
        "course_code": grade.course_code,
        "score": grade.score,
    }


@router.post("/", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
def register_student(student: StudentCreate, db: Session = Depends(get_db)):
    existing_student = (
        db.query(Student)
        .filter(Student.student_number == student.student_number)
        .first()
    )
    if existing_student:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu öğrenci numarası zaten kayıtlı.",
        )

    new_student = Student(**student.model_dump())
    db.add(new_student)
    db.commit()
    db.refresh(new_student)
    return new_student


@router.post("/session-preference", status_code=status.HTTP_200_OK)
def set_session_preference(
    response: Response,
    theme: str = Query(default="light", pattern="^(light|dark)$"),
):
    response.set_cookie(
        key="ui_theme",
        value=theme,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"status": "updated", "theme": theme}


@router.get("/by-faculty", response_model=Union[List[StudentResponse], str])
def get_students_by_faculty(
    faculty: str = "Faculty of Engineering",
    db: Session = Depends(get_db),
    output_format: str = Query(default="json", alias="format"),
):
    statement = text("SELECT * FROM students WHERE faculty = :faculty")
    rows = db.execute(statement, {"faculty": faculty}).mappings().all()

    if output_format.lower() == "html":
        safe_faculty = html.escape(faculty, quote=True)
        items_html = "".join(
            f"<li>{html.escape(str(row['first_name']), quote=True)} "
            f"{html.escape(str(row['last_name']), quote=True)} "
            f"({html.escape(str(row['student_number']), quote=True)}) - "
            f"{html.escape(str(row['major']), quote=True)}</li>"
            for row in rows
        )
        html_content = (
            "<!DOCTYPE html><html><body>"
            f"<h1>Fakülte Sonuçları: {safe_faculty}</h1>"
            f"<ul>{items_html}</ul>"
            "</body></html>"
        )
        return HTMLResponse(content=html_content, status_code=status.HTTP_200_OK)

    return rows


@router.get("/{student_number}", response_model=StudentResponse)
def get_student_by_number(student_number: str, db: Session = Depends(get_db)):
    statement = text(
        "SELECT * FROM students WHERE student_number = :student_number"
    )
    student = db.execute(
        statement, {"student_number": student_number}
    ).mappings().first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Öğrenci bulunamadı.",
        )
    return student