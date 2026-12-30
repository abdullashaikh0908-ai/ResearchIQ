
import fitz


def extract_pdf_text(path: str):
    doc = fitz.open(path)

    pages = []
    page_texts = []

    for page_number, page in enumerate(doc, start=1):
        page_text = page.get_text("text").strip()

        pages.append({
            "page": page_number,
            "text": page_text
        })

        page_texts.append(
            f"\n[PAGE {page_number}]\n{page_text}"
        )

    full_text = "\n".join(page_texts).strip()

    return full_text, len(doc), pages
