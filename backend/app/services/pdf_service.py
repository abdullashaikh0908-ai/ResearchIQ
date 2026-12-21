import fitz
def extract_pdf_text(path: str):
    doc = fitz.open(path)
    return "\n".join(page.get_text("text") for page in doc).strip(), len(doc)
