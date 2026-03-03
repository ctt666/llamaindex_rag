from llmsherpa.readers import LayoutPDFReader

import pytest

@pytest.mark.parametrize(
    "pdf_url",
    [
        "https://arxiv.org/pdf/1910.13461.pdf",
        # "https://arxiv.org/pdf/2212.14024.pdf",
    ]
)
def test_layout_pdfreader_reads_pdf(pdf_url):
    llmsherpa_api_url = "https://readers.llmsherpa.com/api/document/developer/parseDocument?renderFormat=all"
    pdf_reader = LayoutPDFReader(llmsherpa_api_url)
    doc = pdf_reader.read_pdf(pdf_url)
    assert doc is not None
    # 可选：检查doc对象包含关键属性
    assert hasattr(doc, "text") or hasattr(doc, "pages")