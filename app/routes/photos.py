from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import PrescriptionPhoto, User
from app.security import require_role
from app.templating import UPLOAD_DIR

router = APIRouter(tags=["photos"])


@router.get("/photos/{photo_id}")
def view_photo(
    photo_id: int,
    _: User = Depends(require_role("staff", "doctor")),
    db: Session = Depends(get_db),
):
    """Serve prescription photo only to authenticated staff or doctor."""
    photo = db.query(PrescriptionPhoto).filter(PrescriptionPhoto.id == photo_id).first()
    if not photo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found.")
    file_path = (UPLOAD_DIR / photo.file_path).resolve()
    if not str(file_path).startswith(str(UPLOAD_DIR.resolve())) or not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo file missing.")
    return FileResponse(path=file_path, media_type=photo.content_type)
