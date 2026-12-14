"""End-to-end checks on synthetic documents. No user files or network needed."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import docx
import openpyxl
import pptx
import pymupdf
import pypandoc
from pypdf import PdfReader, PdfWriter
import xlsxwriter

SCRIPT = Path(__file__).resolve().parents[1] / "parse_docs.py"
TOKEN = "中文办公测试2026"


class DocumentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.task = Path(tmp.name)
        self.raw = self.task / "raw"
        self.raw.mkdir()

    def check_extraction(self, expected):
        parsed = subprocess.run(
            [sys.executable, "-X", "utf8", SCRIPT, self.task, "--engine", "markitdown"],
            encoding="utf-8", capture_output=True, timeout=180,
        )
        self.assertEqual(parsed.returncode, 0, parsed.stdout + parsed.stderr)
        for path, token in expected.items():
            with self.subTest(file=path.name):
                results = list((self.task / "parsed" / path.name).rglob("*.md"))
                self.assertEqual(len(results), 1)
                self.assertIn(token, results[0].read_text(encoding="utf-8"))

    def test_office_round_trip(self):
        word = self.raw / "文稿 A.docx"
        pypandoc.convert_text(TOKEN, "docx", format="md", outputfile=str(word))
        self.assertIn(TOKEN, docx.Document(word).paragraphs[0].text)
        self.assertIn(TOKEN, pypandoc.convert_file(str(word), "plain"))

        slides = self.raw / "演示 A.pptx"
        deck = pptx.Presentation()
        deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = TOKEN
        deck.save(slides)
        self.assertEqual(pptx.Presentation(slides).slides[0].shapes.title.text, TOKEN)

        sheet = self.raw / "数据 A.xlsx"
        with xlsxwriter.Workbook(str(sheet), {"in_memory": True}) as book:
            ws = book.add_worksheet("统计")
            ws.write_row("A1", ["项目", "数量"])
            ws.write_row("A2", [TOKEN, 125])
            ws.write_row("A3", ["其他", 230])
            ws.write_formula("B4", "=SUM(B2:B3)", None, 355)
        self.assertEqual(openpyxl.load_workbook(sheet)["统计"]["B4"].value, "=SUM(B2:B3)")
        # The cached value was supplied by the writer. This is not Excel recalculation.
        cached = openpyxl.load_workbook(sheet, data_only=True)["统计"]
        self.assertEqual(cached["B4"].value, cached["B2"].value + cached["B3"].value)
        self.check_extraction({word: TOKEN, slides: TOKEN, sheet: TOKEN})

    def test_pdf_page_order_and_extraction(self):
        with pymupdf.open() as src:
            for label in ("First 123", "Second 456"):
                src.new_page().insert_text((50, 80), label)
            reader = PdfReader(BytesIO(src.tobytes()))
        writer = PdfWriter()
        writer.append(reader, pages=[1, 0])
        writer.add_page(reader.pages[1])
        path = self.raw / "重排 抽页.pdf"
        writer.write(path)
        with pymupdf.open(path) as result:
            self.assertEqual([page.get_text().strip() for page in result],
                             ["Second 456", "First 123", "Second 456"])
        self.check_extraction({path: "Second 456"})


if __name__ == "__main__":
    unittest.main()
