"""統計與篩選問答 CSV。隨附原始檔沒有表頭，工具匯出的 CSV 有表頭。預設只列欄位和統計，不印出問答。"""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import tempfile

DEFAULT = Path(__file__).with_name("Gossiping-QA-pos-Dataset-2_0.csv")
HEADER = ["question", "answer", "positive probability"]


def probability(text):
    try:
        score = Decimal(text)
    except InvalidOperation:
        score = Decimal("NaN")
    if not score.is_finite() or not 0 <= score <= 1 or "_" in text:
        raise ValueError("機率必須是 0 到 1 之間的有限數值")
    return score


def select(stream, threshold, deduplicate=False, writer=None):
    rows = above = empty = duplicates = 0
    total = Decimal(0)
    low, high = Decimal(1), Decimal(0)
    has_header = False
    seen = set()
    reader = csv.reader(stream, strict=True)
    try:
        for index, row in enumerate(reader):
            if index == 0 and row == HEADER:
                has_header = True
                continue
            if len(row) != 3:
                raise ValueError("每筆應有三欄")
            question, answer, raw = row
            score = probability(raw)
            total += score
            rows += 1
            low, high = min(low, score), max(high, score)
            if score <= threshold:
                continue
            above += 1
            pair = question.strip(), answer.strip()
            if not all(pair):
                empty += 1
                continue
            if deduplicate:
                if pair in seen:
                    duplicates += 1
                    continue
                seen.add(pair)
            if writer:
                writer.writerow(row)
    except (csv.Error, ValueError) as exc:
        raise ValueError(f"第 {reader.line_num} 行附近，{exc}") from exc
    if not rows:
        raise ValueError("找不到問答資料")
    return dict(columns=HEADER.copy(), input_has_header=has_header,
                rows=rows, minimum=float(low), maximum=float(high), mean=float(total / rows),
                threshold=float(threshold), above=above, empty=empty, deduplicate=deduplicate,
                duplicates=duplicates, kept=above - empty - duplicates)


def process(source, threshold, deduplicate=False, output=None):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        if output is None:
            return select(stream, threshold, deduplicate)
        if output.exists() or output.is_symlink():
            raise FileExistsError("輸出路徑已存在，請選新檔名")
        with tempfile.TemporaryDirectory(dir=output.parent) as folder:
            pending = Path(folder) / "data.csv"
            with pending.open("w", encoding="utf-8", newline="") as dest:
                writer = csv.writer(dest)
                writer.writerow(HEADER)
                report = select(stream, threshold, deduplicate, writer)
            if not report["kept"]:
                raise ValueError("沒有符合條件的完整問答，未建立輸出檔")
            # Never replace a file created by another process during the scan.
            os.link(pending, output)
            return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=DEFAULT, help="預設讀取隨附 CSV")
    parser.add_argument("--above", default="0.5", help="只保留嚴格大於門檻的資料，預設 0.5")
    parser.add_argument("--deduplicate", action="store_true", help="同一組問答保留第一筆")
    parser.add_argument("--out", type=Path, help="輸出含表頭的 UTF-8 CSV，需使用新檔名")
    parser.add_argument("--json", action="store_true", help="以 JSON 顯示統計結果")
    args = parser.parse_args()
    try:
        report = process(args.source, probability(args.above), args.deduplicate, args.out)
    except (OSError, ValueError) as error:
        parser.exit(1, f"無法處理 CSV，{error}\n")
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        header = "有表頭" if report["input_has_header"] else "沒有表頭，第一列為資料"
        print(f"輸入 CSV {header}。欄位順序為 {', '.join(report['columns'])}")
        print("全部 {rows:,} 筆，最低 {minimum:.9f}，最高 {maximum:.9f}，平均 {mean:.9f}".format(**report))
        print("嚴格大於 {threshold} 共 {above:,} 筆，排除空白問答 {empty:,} 筆".format(**report))
        if args.deduplicate:
            print("排除重複問答 {duplicates:,} 筆".format(**report))
        print("保留 {kept:,} 筆".format(**report))
        if args.out:
            print(f"寫入 {args.out}")


if __name__ == "__main__":
    main()
