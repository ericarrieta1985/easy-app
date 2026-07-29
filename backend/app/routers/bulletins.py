from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services.bulletin_store import delete_bulletin, get_bulletin, list_bulletins, save_bulletins

router = APIRouter()


@router.get("/bulletins")
def get_bulletins() -> dict[str, object]:
    bulletins = list_bulletins()
    return {"bulletins": bulletins, "count": len(bulletins)}


@router.get("/bulletins/{bulletin_id}")
def get_bulletin_by_id(bulletin_id: str) -> dict[str, object]:
    bulletin = get_bulletin(bulletin_id)
    if not bulletin:
        raise HTTPException(status_code=404, detail="Exam bulletin not found")
    return {"bulletin": {k: v for k, v in bulletin.items() if k != "stored_filename"}}


@router.post("/bulletins/upload")
async def upload_bulletins(
    exam_bulletins: list[UploadFile] = File(...),
) -> dict[str, object]:
    if not exam_bulletins:
        raise HTTPException(status_code=400, detail="Upload at least one exam bulletin PDF")

    uploads: list[tuple[str, bytes]] = []
    for upload in exam_bulletins:
        if upload.content_type not in {"application/pdf", "application/octet-stream"}:
            raise HTTPException(
                status_code=400,
                detail=f"{upload.filename} must be a PDF file",
            )
        pdf_bytes = await upload.read()
        if not pdf_bytes:
            raise HTTPException(status_code=400, detail=f"{upload.filename} is empty")
        uploads.append((upload.filename or "bulletin.pdf", pdf_bytes))

    saved = save_bulletins(uploads)
    return {
        "uploaded": saved,
        "count": len(saved),
    }


@router.delete("/bulletins/{bulletin_id}")
def remove_bulletin(bulletin_id: str) -> dict[str, str]:
    if not delete_bulletin(bulletin_id):
        raise HTTPException(status_code=404, detail="Exam bulletin not found")
    return {"status": "deleted", "id": bulletin_id}
