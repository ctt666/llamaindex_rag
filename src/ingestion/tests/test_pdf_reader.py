from llama_index.readers.paddle_ocr import PDFPaddleOCRReader
from pathlib import Path

# Initialize the reader (default language is English)
reader = PDFPaddleOCRReader(lang="en")

# Path to your PDF file
pdf_path = Path("/Users/ctt/Desktop/jupyter-test/llamaindex-rag/src/ingestion/tests/data/test-parse.pdf")

# Extract documents from the PDF
elements = reader.extract_page_elements(pdf_path, 0)

print("finish")

