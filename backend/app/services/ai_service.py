
import json
import re
import asyncio
from collections import Counter

import httpx

from ..config import GEMINI_API_KEY, GEMINI_MODEL


class AIServiceError(Exception):
    pass


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

# Papers up to this size are sent in one Gemini request.
# Larger papers use section-based processing.
DIRECT_PROCESSING_LIMIT = 45000

# Chunk settings for larger papers and chat retrieval.
CHUNK_SIZE = 9000
CHUNK_OVERLAP = 700


# --------------------------------------------------
# JSON AND TEXT HELPERS
# --------------------------------------------------

def parse_json(raw):
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)


def split_into_chunks(
    text,
    chunk_size=CHUNK_SIZE,
    overlap=CHUNK_OVERLAP
):
    text = (text or "").strip()

    if not text:
        return []

    chunks = []
    start = 0

    while start < len(text):

        end = min(start + chunk_size, len(text))

        if end < len(text):
            split_at = text.rfind("\n", start, end)

            if split_at > start + chunk_size // 2:
                end = split_at

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = max(end - overlap, start + 1)

    return chunks


def get_page_label(chunk):
    pages = re.findall(
        r"\[PAGE\s+(\d+)\]",
        chunk,
        re.IGNORECASE
    )

    if not pages:
        return "Page number unavailable"

    unique_pages = list(dict.fromkeys(pages))

    if len(unique_pages) == 1:
        return f"Page {unique_pages[0]}"

    return f"Pages {unique_pages[0]}–{unique_pages[-1]}"


def get_paper_chunks(text):
    return split_into_chunks(text)


def analysis_fallback(raw):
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
        "confidence_note": (
            "The paper was processed, but the response "
            "could not be parsed into structured fields."
        )
    }


# --------------------------------------------------
# GEMINI API
# --------------------------------------------------

async def ask_gemini(
    prompt,
    json_mode=False,
    max_output_tokens=4096
):

    if not GEMINI_API_KEY:
        raise AIServiceError(
            "Gemini API key is missing. "
            "Add GEMINI_API_KEY to backend/.env."
        )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/"
        f"models/{GEMINI_MODEL}:generateContent"
    )

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.25,
            "maxOutputTokens": max_output_tokens
        }
    }

    if json_mode:
        payload["generationConfig"]["responseMimeType"] = (
            "application/json"
        )

    # Three attempts maximum for temporary server/network errors.
    # Quota errors (429) are never retried.
    max_attempts = 3

    async with httpx.AsyncClient(timeout=180) as client:

        for attempt in range(max_attempts):

            try:
                response = await client.post(
                    url,
                    headers={
                        "x-goog-api-key": GEMINI_API_KEY
                    },
                    json=payload
                )

                if response.status_code == 200:

                    try:
                        return response.json()[
                            "candidates"
                        ][0]["content"]["parts"][0]["text"]

                    except (
                        KeyError,
                        IndexError,
                        TypeError
                    ):
                        raise AIServiceError(
                            "Gemini returned an empty response."
                        )

                # Do not retry quota or rate-limit errors.
                if response.status_code == 429:
                    raise AIServiceError(
                        "Gemini quota or rate limit exceeded. "
                        "Check your usage and reset time: "
                        + response.text
                    )

                # Retry temporary server errors only.
                if response.status_code in (
                    408, 500, 502, 503, 504
                ):

                    if attempt < max_attempts - 1:
                        await asyncio.sleep(2 ** attempt)
                        continue

                try:
                    detail = response.json().get(
                        "error", {}
                    ).get("message", response.text)

                except Exception:
                    detail = response.text

                raise AIServiceError(
                    f"Gemini API error "
                    f"({response.status_code}): {detail}"
                )

            except (
                httpx.TimeoutException,
                httpx.NetworkError
            ) as error:

                if attempt < max_attempts - 1:
                    await asyncio.sleep(2 ** attempt)
                    continue

                raise AIServiceError(
                    "Gemini connection failed after retries: "
                    + str(error)
                )

    raise AIServiceError(
        "Gemini request failed after multiple attempts."
    )


# --------------------------------------------------
# PAPER ANALYSIS PROMPT
# --------------------------------------------------

def build_analysis_prompt(paper_text):

    return f"""
You are an academic research paper analysis assistant.

Analyse the COMPLETE academic paper provided below.

Return ONLY valid JSON with these exact keys:

{{
    "title": "",
    "summary": "",
    "research_objectives": [],
    "methodology": "",
    "datasets_and_tools": [],
    "key_findings": [],
    "limitations": [],
    "future_work": [],
    "research_gaps": [
        {{
            "gap": "",
            "why_it_matters": "",
            "possible_direction": ""
        }}
    ],
    "keywords": [],
    "paper_type": "",
    "confidence_note": ""
}}

ANALYSIS REQUIREMENTS:

1. Read and consider the entire supplied paper.
2. Identify the actual research objectives.
3. Explain the research methodology accurately.
4. Include datasets, tools, algorithms and models.
5. Preserve important numerical results and statistics.
6. Distinguish accuracy, precision, recall and F1-score.
7. Do not confuse completed experiments with proposed experiments.
8. Include incomplete experiments where relevant.
9. Identify limitations actually discussed in the paper.
10. Do not invent references, authors, results or datasets.
11. If information is unavailable, write "Not clearly specified".
12. Avoid repeating the same information unnecessarily.
13. Use the confidence_note to disclose important limitations
    in the available paper text.

COMPLETE PAPER:

{paper_text}
"""


# --------------------------------------------------
# COMPLETE PAPER ANALYSIS
# --------------------------------------------------

async def analyze_paper(text):

    text = (text or "").strip()

    if not text:
        raise AIServiceError(
            "No readable text was found in this paper."
        )

    # Normal-sized papers: one request for the whole document.
    if len(text) <= DIRECT_PROCESSING_LIMIT:

        prompt = build_analysis_prompt(text)

        raw = await ask_gemini(
            prompt,
            json_mode=True,
            max_output_tokens=4096
        )

        try:
            result = parse_json(raw)

            if not isinstance(result, dict):
                raise ValueError("Invalid analysis format.")

            return result

        except Exception:
            return analysis_fallback(raw)

    # Longer papers: process all sections separately.
    chunks = get_paper_chunks(text)

    section_summaries = []

    for index, chunk in enumerate(chunks, start=1):

        prompt = f"""
Analyse this section of an academic research paper.

Section {index} of {len(chunks)}.

Extract:
- Research objectives
- Methodology
- Datasets and tools
- Key findings
- Numerical results
- Limitations
- Future work
- Research gaps
- References visible in this section

Do not invent information.
Preserve important numbers.
Do not assume this section represents the entire paper.

SECTION:
{chunk}
"""

        summary = await ask_gemini(
            prompt,
            max_output_tokens=1800
        )

        section_summaries.append(
            f"SECTION {index}:\n{summary}"
        )

    combined = "\n\n".join(section_summaries)

    final_prompt = f"""
Prepare a complete academic research paper analysis
using ALL the section summaries below.

Return ONLY valid JSON with these exact keys:

{{
    "title": "",
    "summary": "",
    "research_objectives": [],
    "methodology": "",
    "datasets_and_tools": [],
    "key_findings": [],
    "limitations": [],
    "future_work": [],
    "research_gaps": [
        {{
            "gap": "",
            "why_it_matters": "",
            "possible_direction": ""
        }}
    ],
    "keywords": [],
    "paper_type": "",
    "confidence_note": ""
}}

Consider every section.
Preserve numerical results.
Do not invent missing information.
Distinguish completed and incomplete experiments.

SECTION SUMMARIES:

{combined}
"""

    raw = await ask_gemini(
        final_prompt,
        json_mode=True,
        max_output_tokens=4096
    )

    try:
        result = parse_json(raw)

        if not isinstance(result, dict):
            raise ValueError("Invalid analysis format.")

        return result

    except Exception:
        return analysis_fallback(raw)


# --------------------------------------------------
# CHAT WITH THE COMPLETE PAPER
# --------------------------------------------------

async def answer_question(text, question):

    chunks = get_paper_chunks(text)

    if not chunks:
        raise AIServiceError(
            "No readable paper content is available."
        )

    stop_words = {
        "what", "when", "where", "which", "who", "whom",
        "whose", "why", "how", "does", "did", "was", "were",
        "are", "is", "the", "and", "for", "from", "with",
        "this", "that", "these", "those", "about", "explain",
        "describe", "tell", "give", "show", "paper", "please",
        "can", "could", "would", "should", "have", "has",
        "had", "its", "their", "they", "them", "into"
    }

    terms = [
        word.lower()
        for word in re.findall(
            r"[a-zA-Z0-9]+",
            question
        )
        if len(word) > 2 and word.lower() not in stop_words
    ]

    ranked = []

    # Search all chunks in the complete paper.
    for index, chunk in enumerate(chunks):

        lower_chunk = chunk.lower()

        score = sum(
            lower_chunk.count(term)
            * (2 if len(term) >= 7 else 1)
            for term in terms
        )

        if question.lower() in lower_chunk:
            score += 10

        ranked.append((score, index, chunk))

    ranked.sort(
        key=lambda item: item[0],
        reverse=True
    )

    # Select the most relevant sections.
    selected = ranked[:7]

    # Restore original document order.
    selected.sort(
        key=lambda item: item[1]
    )

    excerpts = []

    for score, index, chunk in selected:

        excerpts.append(
            f"""
DOCUMENT SECTION {index + 1}
{get_page_label(chunk)}

{chunk}
"""
        )

    prompt = f"""
You are an academic research assistant.

Answer the user's question using ONLY the supplied
excerpts from the user's uploaded paper.

QUESTION:
{question}

PAPER EXCERPTS:
{"".join(excerpts)}

RULES:

1. Answer directly and accurately.
2. Do not invent information.
3. If the excerpts do not contain enough evidence,
   clearly say so.
4. Include page numbers when available.
5. Support important claims with specific evidence.
6. Distinguish reported results from interpretation.
7. Never invent page numbers or references.
8. Acknowledge when the selected excerpts do not
   contain sufficient evidence.

Provide a clear academic answer.
"""

    return await ask_gemini(
        prompt,
        max_output_tokens=2500
    )


# --------------------------------------------------
# COMPARE PAPERS
# --------------------------------------------------

async def compare_papers(items):

    notes = []

    for index, paper in enumerate(items, 1):

        analysis = paper.get("analysis") or {}

        notes.append(
            f"""
STUDY {index}: {paper.get('title')}

Summary:
{analysis.get('summary', '')[:1700]}

Methodology:
{analysis.get('methodology', '')}

Findings:
{analysis.get('key_findings', [])}

Limitations:
{analysis.get('limitations', [])}
"""
        )

    return await ask_gemini(
        """
Compare these academic papers objectively.

Include:
- Overall synthesis
- Common themes
- Methodological differences
- Agreements and contradictions
- Strengths and limitations
- Combined research directions

Use headings and a Markdown table where useful.
Do not invent missing information.

""" + "\n\n".join(notes),
        max_output_tokens=4096
    )


# --------------------------------------------------
# LITERATURE REVIEW
# --------------------------------------------------

async def literature_review(items, topic=""):

    notes = "\n\n".join(
        f"""
TITLE: {paper.get('title')}

SUMMARY:
{(paper.get('analysis') or {}).get('summary', '')[:1700]}

METHOD:
{(paper.get('analysis') or {}).get('methodology', '')}

FINDINGS:
{(paper.get('analysis') or {}).get('key_findings', [])}

LIMITATIONS:
{(paper.get('analysis') or {}).get('limitations', [])}
"""
        for paper in items
    )

    return await ask_gemini(
        f"""
Draft a structured literature review based ONLY
on the supplied notes.

Focus:
{topic or 'Infer a common theme from the supplied studies.'}

Include:
- Introduction
- Thematic synthesis
- Methodological patterns
- Agreements and disagreements
- Research gaps
- Research opportunities

Do not fabricate authors, years, quotations or references.
Mark where verified citations must be inserted.
This is a draft requiring human review.

SOURCE NOTES:
{notes}
""",
        max_output_tokens=4096
    )


# --------------------------------------------------
# REFERENCE EXTRACTION
# --------------------------------------------------

async def extract_citations(text):

    text = (text or "").strip()

    if not text:
        return {
            "references": [],
            "citation_style_guess": "Unable to determine",
            "note": "No readable paper text was available."
        }

    # Normal-sized paper: extract from the whole paper
    # in one request.
    if len(text) <= DIRECT_PROCESSING_LIMIT:

        prompt = f"""
Extract the references and bibliography entries
visible in this COMPLETE academic paper.

Return ONLY valid JSON:

{{
    "references": [],
    "citation_style_guess": "",
    "note": ""
}}

RULES:

- Examine the entire paper, especially its references section.
- Extract only references actually visible in the text.
- Do not invent author names, titles, years or DOIs.
- Do not treat ordinary in-text citations as complete references.
- Preserve the original wording where possible.
- If no references are visible, return an empty array.

COMPLETE PAPER:

{text}
"""

        raw = await ask_gemini(
            prompt,
            json_mode=True,
            max_output_tokens=4096
        )

        try:
            result = parse_json(raw)

            references = result.get("references", [])

            if not isinstance(references, list):
                references = []

            unique_references = []
            seen = set()

            for reference in references:

                if not isinstance(reference, str):
                    continue

                reference = reference.strip()
                key = re.sub(
                    r"\s+",
                    " ",
                    reference
                ).lower()

                if reference and key not in seen:
                    seen.add(key)
                    unique_references.append(reference)

            return {
                "references": unique_references,
                "citation_style_guess": result.get(
                    "citation_style_guess",
                    "Unable to determine"
                ),
                "note": result.get("note", "")
            }

        except Exception:
            return {
                "references": [],
                "citation_style_guess": "Unable to determine",
                "note": (
                    "The paper was processed, but the "
                    "reference response could not be parsed."
                )
            }

    # Longer papers: process every section.
    chunks = get_paper_chunks(text)

    all_references = []
    styles = []
    notes = []

    for index, chunk in enumerate(chunks, start=1):

        prompt = f"""
Extract complete references actually visible
in this section of an academic paper.

Return ONLY valid JSON:

{{
    "references": [],
    "citation_style_guess": "",
    "note": ""
}}

Do not invent references.
Do not treat incomplete in-text citations as full references.
Preserve original wording.

SECTION {index} OF {len(chunks)}:

{chunk}
"""

        raw = await ask_gemini(
            prompt,
            json_mode=True,
            max_output_tokens=1800
        )

        try:
            result = parse_json(raw)

            references = result.get("references", [])

            if isinstance(references, list):
                all_references.extend(references)

            style = result.get("citation_style_guess")

            if style:
                styles.append(style)

            if result.get("note"):
                notes.append(result["note"])

        except Exception:
            notes.append(
                f"Could not parse section {index}."
            )

    unique_references = []
    seen = set()

    for reference in all_references:

        if not isinstance(reference, str):
            continue

        reference = reference.strip()

        key = re.sub(
            r"\s+",
            " ",
            reference
        ).lower()

        if reference and key not in seen:
            seen.add(key)
            unique_references.append(reference)

    style_counts = Counter(styles)

    best_style = (
        style_counts.most_common(1)[0][0]
        if style_counts
        else "Unable to determine"
    )

    return {
        "references": unique_references,
        "citation_style_guess": best_style,
        "note": (
            "The complete paper was processed section by section. "
            + " ".join(notes)
        )
    }
