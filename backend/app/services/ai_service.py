
import json
import re
import asyncio
import httpx

from ..config import GEMINI_API_KEY, GEMINI_MODEL

class AIServiceError(Exception):
    pass

def parse_json(raw):
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    return json.loads(raw)

async def ask_gemini(prompt, json_mode=False):
    if not GEMINI_API_KEY:
        raise AIServiceError(
            "Gemini API key is missing. Add GEMINI_API_KEY to backend/.env."
        )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/"
        f"models/{GEMINI_MODEL}:generateContent"
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.25,
            "maxOutputTokens": 4096
        }
    }

    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"

    max_attempts = 4

    async with httpx.AsyncClient(timeout=120) as client:
        for attempt in range(max_attempts):
            try:
                response = await client.post(
                    url,
                    headers={"x-goog-api-key": GEMINI_API_KEY},
                    json=payload
                )

                if response.status_code == 200:
                    try:
                        return response.json()["candidates"][0]["content"]["parts"][0]["text"]
                    except (KeyError, IndexError, TypeError):
                        raise AIServiceError("Gemini returned an empty response.")

                if response.status_code in (408, 429, 500, 502, 503, 504):
                    if attempt < max_attempts - 1:
                        await asyncio.sleep(2 ** attempt)
                        continue

                try:
                    detail = response.json().get("error", {}).get(
                        "message", response.text
                    )
                except Exception:
                    detail = response.text

                raise AIServiceError(
                    f"Gemini API error ({response.status_code}): {detail}"
                )

            except (httpx.TimeoutException, httpx.NetworkError) as e:
                if attempt < max_attempts - 1:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise AIServiceError(
                    f"Gemini connection failed after retries: {str(e)}"
                )

    raise AIServiceError("Gemini request failed after multiple attempts.")

async def analyze_paper(text):
    prompt = """Analyze this academic paper. Return ONLY valid JSON with keys:
title, summary, research_objectives (array), methodology, datasets_and_tools (array),
key_findings (array), limitations (array), future_work (array),
research_gaps (array of objects with gap, why_it_matters, possible_direction),
keywords (array), paper_type, confidence_note.
Do not invent details. Use 'Not clearly specified' when information is absent.
PAPER TEXT:
""" + text[:28000]

    raw = await ask_gemini(prompt, True)

    try:
        return parse_json(raw)
    except Exception:
        return {
            "title": "Paper analysis",
            "summary": raw,
            "research_objectives": [],
            "methodology": "",
            "datasets_and_tools": [],
            "key_findings": [],
            "limitations": [],
            "future_work": [],
            "research_gaps": [],
            "keywords": [],
            "paper_type": "Research paper",
            "confidence_note": "AI response could not be parsed into structured fields."
        }

async def answer_question(text, question):
    terms = set(re.findall(r"[a-zA-Z]{4,}", question.lower()))
    chunks = [
        text[i:i + 2200]
        for i in range(0, min(len(text), 70000), 1700)
    ]

    ranked = sorted(
        chunks,
        key=lambda c: sum(t in c.lower() for t in terms),
        reverse=True
    )[:5]

    prompt = f"""Answer using ONLY these excerpts from the user's paper.
If the answer is absent, say so.
Do not invent facts or citations.
QUESTION: {question}
EXCERPTS:
""" + "\n\n---\n\n".join(ranked)[:11000]

    return await ask_gemini(prompt)

async def compare_papers(items):
    notes = []

    for i, p in enumerate(items, 1):
        a = p.get("analysis") or {}
        notes.append(
            f"STUDY {i}: {p.get('title')}\n"
            f"Summary: {a.get('summary', '')[:1700]}\n"
            f"Method: {a.get('methodology', '')}\n"
            f"Findings: {a.get('key_findings', [])}"
        )

    return await ask_gemini(
        """Compare these papers objectively. Include an overall synthesis,
common themes, methodological differences, agreements/contradictions,
strengths and limitations, and combined research directions.
Use headings and a Markdown table where useful.
Do not invent missing information.

""" + "\n\n".join(notes)
    )

async def literature_review(items, topic=""):
    notes = "\n\n".join(
        f"TITLE: {p.get('title')}\n"
        f"SUMMARY: {(p.get('analysis') or {}).get('summary', '')[:1700]}\n"
        f"METHOD: {(p.get('analysis') or {}).get('methodology', '')}\n"
        f"FINDINGS: {(p.get('analysis') or {}).get('key_findings', [])}"
        for p in items
    )

    return await ask_gemini(
        f"""Draft a structured literature review based ONLY on the supplied notes.
Focus: {topic or 'infer a common theme'}.
Include introduction, thematic synthesis, methodological patterns,
disagreements/gaps, and research opportunity.
Do not fabricate authors, years, quotations, or references.
Mark where verified citations must be inserted.
This is a draft requiring human review.

SOURCE NOTES:
{notes}"""
    )

async def extract_citations(text):
    raw = await ask_gemini(
        """Extract references visible in this paper. Return ONLY JSON:
{"references":["..."],"citation_style_guess":"...","note":"..."}.
Do not invent references. If none are visible, return an empty array.

""" + text[-18000:],
        True
    )

    try:
        return parse_json(raw)
    except Exception:
        return {
            "references": [],
            "citation_style_guess": "Unable to determine",
            "note": raw
        }