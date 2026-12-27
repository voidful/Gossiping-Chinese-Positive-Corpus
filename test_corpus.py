import csv
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from corpus import HEADER, probability, process, select


class CorpusTests(unittest.TestCase):
    def test_first_row_is_data_and_boundary_is_exclusive(self):
        source = StringIO("早安,你好,0.90000000000000001\n好嗎,很好,0.9\n")
        result = select(source, probability("0.9"))
        self.assertEqual((result["rows"], result["above"], result["kept"]), (2, 1, 1))

    def test_report_only_names_known_columns(self):
        for header in ["", ",".join(HEADER) + "\n"]:
            text = header + "question,private-example,0.92\n"
            report = select(StringIO(text), probability("0.5"))
            self.assertEqual(report["input_has_header"], bool(header))
            self.assertEqual(report["columns"], HEADER)
            self.assertEqual(report["rows"], 1)
            self.assertNotIn("private-example", str(report))

    def test_trim_only_for_comparison(self):
        source = StringIO(" 你好 ,謝謝,0.81\n你好,謝謝,0.9\n,謝謝,0.92\n提問, ,1\n")
        saved = StringIO()
        result = select(source, probability("0.8"), True, csv.writer(saved))
        self.assertEqual((result["empty"], result["duplicates"], result["kept"]), (2, 1, 1))
        self.assertEqual(next(csv.reader(StringIO(saved.getvalue()))), [" 你好 ", "謝謝", "0.81"])

    def test_bom_quoted_csv_and_output_header(self):
        with TemporaryDirectory() as d:
            source, dest = Path(d) / "測試.csv", Path(d) / "輸出.csv"
            source.write_text('"測試,問題","兩\n行",0.91\n', encoding="utf-8-sig")
            result = process(source, probability("0.5"), output=dest)
            self.assertFalse(result["input_has_header"])
            self.assertEqual(result["columns"], HEADER)
            self.assertEqual(process(dest, probability("0.5")), {**result, "input_has_header": True})
            with dest.open(encoding="utf-8", newline="") as f:
                self.assertEqual(list(csv.reader(f)), [HEADER, ["測試,問題", "兩\n行", "0.91"]])
            with self.assertRaises(FileExistsError):
                process(source, probability("0.5"), output=dest)

    def test_bad_rows_and_empty_selection_do_not_publish_output(self):
        with TemporaryDirectory() as d:
            source, dest = Path(d) / "input.csv", Path(d) / "output.csv"
            for row in ["a,b", "a,b,c,d", "a,b,NaN", "a,b,inf", "a,b,-1", "a,b,2", '"a,b,0.9']:
                source.write_text("a,b,1\n" + row, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "第 2 行"):
                    process(source, probability("0.5"), output=dest)
                self.assertFalse(dest.exists())
            source.write_text("a,b,0.5\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                process(source, probability("0.5"), output=dest)
            self.assertFalse(dest.exists())
