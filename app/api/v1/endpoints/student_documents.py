import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import StudentDocument
from app.models.entities import Student, User

router = APIRouter(prefix="/student-documents", tags=["Student Documents"])
STORAGE_DIR = Path(os.getenv("APAS_DOCUMENT_STORAGE", "uploads/student_documents")).resolve()
MAX_FILE_SIZE = 10 * 1024 * 1024
ALLOWED_CATEGORIES = {"IDENTITY", "ENROLLMENT", "TRANSCRIPT", "CERTIFICATE", "OTHER"}


def _student_for_user(db: Session, user: User) -> Student:
    student = db.scalar(select(Student).where(Student.user_id == user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    return student


def _document_payload(item: StudentDocument) -> dict:
    return {
        "id": item.id, "student_id": item.student_id, "title": item.title,
        "category": item.category, "description": item.description,
        "original_filename": item.original_filename, "file_size": item.file_size,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


@router.get("")
def list_documents(
    student_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student", "Administrator")),
):
    role = db.get(__import__("app.models.entities", fromlist=["Role"]).Role, current_user.role_id)
    query = select(StudentDocument).where(StudentDocument.is_active.is_(True))
    if role and role.name == "Student":
        student = _student_for_user(db, current_user)
        query = query.where(StudentDocument.student_id == student.id)
    elif student_id is not None:
        if db.get(Student, student_id) is None:
            raise HTTPException(status_code=404, detail="Student not found.")
        query = query.where(StudentDocument.student_id == student_id)
    rows = db.scalars(query.order_by(StudentDocument.created_at.desc())).all()
    return [_document_payload(item) for item in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_document(
    student_id: int = Form(...),
    title: str = Form(..., min_length=2, max_length=160),
    category: str = Form("OTHER"),
    description: str | None = Form(None, max_length=500),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator")),
):
    if db.get(Student, student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    category = category.strip().upper()
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=422, detail="Invalid document category.")
    if file.content_type != "application/pdf" or not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only PDF documents are accepted.")
    content = await file.read(MAX_FILE_SIZE + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="The maximum file size is 10 MB.")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid PDF.")

    stored_filename = f"{uuid.uuid4().hex}.pdf"
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    target = STORAGE_DIR / stored_filename
    try:
        target.write_bytes(content)
        item = StudentDocument(
            student_id=student_id, title=title.strip(), category=category,
            description=description.strip() if description and description.strip() else None,
            original_filename=Path(file.filename).name[:255], stored_filename=stored_filename,
            file_size=len(content), uploaded_by_user_id=current_user.id,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
    except Exception:
        db.rollback()
        target.unlink(missing_ok=True)
        raise
    return _document_payload(item)


@router.get("/{document_id}/download")
def download_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student", "Administrator")),
):
    item = db.get(StudentDocument, document_id)
    if item is None or not item.is_active:
        raise HTTPException(status_code=404, detail="Document not found.")
    role = db.get(__import__("app.models.entities", fromlist=["Role"]).Role, current_user.role_id)
    if role and role.name == "Student":
        student = _student_for_user(db, current_user)
        if item.student_id != student.id:
            raise HTTPException(status_code=404, detail="Document not found.")
    target = (STORAGE_DIR / item.stored_filename).resolve()
    if target.parent != STORAGE_DIR or not target.is_file():
        raise HTTPException(status_code=404, detail="Document file is unavailable.")
    return FileResponse(target, media_type="application/pdf", filename=item.original_filename)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator")),
):
    item = db.get(StudentDocument, document_id)
    if item is None or not item.is_active:
        raise HTTPException(status_code=404, detail="Document not found.")
    item.is_active = False
    db.commit()
    return None
