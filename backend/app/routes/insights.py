from fastapi import APIRouter, HTTPException, Depends
from ..database import papers
from ..schemas import ChatRequest, CompareRequest, LiteratureRequest
from ..auth import current_user
from .papers import get_paper
from ..services.ai_service import analyze_paper, answer_question, compare_papers, literature_review, extract_citations, AIServiceError
router = APIRouter(prefix="/api/insights", tags=["AI insights"])

def ai_error(e): raise HTTPException(502, str(e))

@router.post("/{pid}/analyze")
async def analyze(pid: str, user=Depends(current_user)):
    p = get_paper(pid, user)
    try: result = await analyze_paper(p.get("text", ""))
    except AIServiceError as e: ai_error(e)
    papers.update_one({"_id": p["_id"], "owner_id": str(user["_id"])}, {"$set": {"analysis": result, "title": result.get("title") or p["title"]}})
    return result

@router.post("/{pid}/chat")
async def chat(pid: str, body: ChatRequest, user=Depends(current_user)):
    p = get_paper(pid, user)
    try: return {"answer": await answer_question(p.get("text", ""), body.question)}
    except AIServiceError as e: ai_error(e)

@router.post("/{pid}/citations")
async def citations(pid: str, user=Depends(current_user)):
    p = get_paper(pid, user)
    try: return await extract_citations(p.get("text", ""))
    except AIServiceError as e: ai_error(e)

@router.post("/compare")
async def compare(body: CompareRequest, user=Depends(current_user)):
    selected = [get_paper(pid, user) for pid in body.paper_ids]
    if any(not p.get("analysis") for p in selected): raise HTTPException(400, "Analyze every selected paper first.")
    try: return {"comparison": await compare_papers(selected)}
    except AIServiceError as e: ai_error(e)

@router.post("/literature-review")
async def literature(body: LiteratureRequest, user=Depends(current_user)):
    selected = [get_paper(pid, user) for pid in body.paper_ids]
    if any(not p.get("analysis") for p in selected): raise HTTPException(400, "Analyze every selected paper first.")
    try: return {"draft": await literature_review(selected, body.topic or "")}
    except AIServiceError as e: ai_error(e)
