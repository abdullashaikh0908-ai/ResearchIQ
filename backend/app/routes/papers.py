
import os
import uuid
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from fastapi.responses import FileResponse

from ..database import papers
from ..config import UPLOAD_DIR, MAX_UPLOAD_MB
from ..auth import current_user
from ..services.pdf_service import extract_pdf_text

router = APIRouter(prefix="/api/papers", tags=["papers"])


def get_paper(pid, user):
    if not ObjectId.is_valid(pid):
        raise HTTPException(404, "Paper not found")

    p = papers.find_one({
        "_id": ObjectId(pid),
        "owner_id": str(user["_id"])
    })

    if not p:
        raise HTTPException(404, "Paper not found")

    return p


def serialize(p):
    return {
        "id": str(p["_id"]),
        "title": p.get("title", "Untitled"),
        "filename": p.get("filename"),
        "pages": p.get("pages", 0),
        "size": p.get("size", 0),
        "uploaded_at": p.get("uploaded_at"),
        "analysis": p.get("analysis")
    }


@router.post("")
async def upload(file: UploadFile = File(...), user=Depends(current_user)):

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF.")

    data = await file.read()

    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(
            413,
            f"File exceeds {MAX_UPLOAD_MB} MB."
        )

    if not data.startswith(b"%PDF"):
        raise HTTPException(
            400,
            "This does not appear to be a valid PDF."
        )

    os.makedirs(UPLOAD_DIR, exist_ok=True)

    stored = uuid.uuid4().hex + ".pdf"
    path = os.path.join(UPLOAD_DIR, stored)

    with open(path, "wb") as f:
        f.write(data)

    try:
        extracted, pages_count, page_texts = extract_pdf_text(path)

    except Exception:
        if os.path.exists(path):
            os.remove(path)

        raise HTTPException(
            400,
            "Could not read this PDF."
        )

    if len(extracted) < 80:
        if os.path.exists(path):
            os.remove(path)

        raise HTTPException(
            422,
            "Very little selectable text found. This may be scanned; OCR it before uploading."
        )

    doc = {
        "owner_id": str(user["_id"]),
        "title": os.path.splitext(file.filename)[0],
        "filename": file.filename,
        "stored_name": stored,
        "text": extracted,
        "page_texts": page_texts,
        "pages": pages_count,
        "size": len(data),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "analysis": None
    }

    result = papers.insert_one(doc)
    doc["_id"] = result.inserted_id

    return serialize(doc)


@router.get("")
def listing(user=Depends(current_user)):

    return [
        serialize(p)
        for p in papers.find(
            {"owner_id": str(user["_id"])},
            {"text": 0, "page_texts": 0}
        ).sort("uploaded_at", -1)
    ]


@router.get("/{pid}")
def detail(pid: str, user=Depends(current_user)):

    p = get_paper(pid, user)

    result = serialize(p)
    result["text_preview"] = p.get("text", "")[:1800]

    return result


@router.get("/{pid}/download")
def download(pid: str, user=Depends(current_user)):

    p = get_paper(pid, user)

    path = os.path.join(UPLOAD_DIR, p["stored_name"])

    if not os.path.exists(path):
        raise HTTPException(
            404,
            "Original PDF is not available on this server."
        )

    return FileResponse(
        path,
        media_type="application/pdf",
        filename=p.get("filename", "paper.pdf")
    )


@router.delete("/{pid}")
def delete(pid: str, user=Depends(current_user)):

    p = get_paper(pid, user)

    path = os.path.join(UPLOAD_DIR, p["stored_name"])

    if os.path.exists(path):
        os.remove(path)

    papers.delete_one({
        "_id": p["_id"],
        "owner_id": str(user["_id"])
    })

    return {"message": "Paper deleted."}
