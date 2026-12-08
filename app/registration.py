import html
from typing import List, Union

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Student
from app.schemas import StudentCreate, StudentResponse

router = APIRouter(prefix="/students", tags=["Students"])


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