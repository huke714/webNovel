from __future__ import annotations

import unittest

from app.services.book_import import parse_docx_chapters, parse_import_bytes, parse_text_chapters


class BookImportParseTests(unittest.TestCase):
    def test_parse_txt_export_format(self) -> None:
        text = """我的书名
========

这是梗概

第1章 开篇
--------
第一段正文。

第二段。

第2章
----
第二章正文。
"""
        chapters = parse_text_chapters(text)
        self.assertEqual(len(chapters), 2)
        self.assertEqual(chapters[0].title, "开篇")
        self.assertIn("第一段正文", chapters[0].content)
        self.assertEqual(chapters[1].title, "第2章")
        self.assertIn("第二章正文", chapters[1].content)

    def test_parse_markdown_headings(self) -> None:
        text = """# 我的书名

## 第1章 风起
第一段。

## 第2章 云涌
第二段。
"""
        chapters = parse_import_bytes(text.encode("utf-8"), "md")
        self.assertEqual(len(chapters), 2)
        self.assertEqual(chapters[0].title, "风起")
        self.assertEqual(chapters[1].title, "云涌")

    def test_parse_single_chapter_fallback(self) -> None:
        text = "只有一章正文，没有章节标题。"
        chapters = parse_text_chapters(text)
        self.assertEqual(len(chapters), 1)
        self.assertEqual(chapters[0].title, "导入章节")
        self.assertEqual(chapters[0].content, text)

    def test_parse_docx_headings(self) -> None:
        from docx import Document

        doc = Document()
        doc.add_heading("我的书名", 0)
        doc.add_heading("第1章 开篇", level=1)
        doc.add_paragraph("第一段。")
        doc.add_heading("第2章 转折", level=1)
        doc.add_paragraph("第二段。")
        buf = __import__("io").BytesIO()
        doc.save(buf)

        chapters = parse_docx_chapters(buf.getvalue())
        self.assertEqual(len(chapters), 2)
        self.assertEqual(chapters[0].title, "开篇")
        self.assertIn("第一段", chapters[0].content)
        self.assertEqual(chapters[1].title, "转折")


if __name__ == "__main__":
    unittest.main()
