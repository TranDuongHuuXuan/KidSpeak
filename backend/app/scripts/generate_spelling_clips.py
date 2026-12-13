"""Tạo audio cho kho âm đánh vần (bảng spelling_clips) từ các từ vựng đã có.

Bài duyệt sau khi có kho âm sẽ tự tạo mảnh còn thiếu; lệnh này dùng để bù cho các bài
đã duyệt TRƯỚC ĐÓ, hoặc tạo lại toàn bộ sau khi đổi giọng / tốc độ đánh vần ở TTS Service.
Mảnh đã có audio được bỏ qua (trừ khi --regenerate); mảnh do chuyên gia ghi âm không bị ghi đè.

Cần TTS Service đang chạy (cd text-to-speech && python app.py) và MinIO, database như khi chạy backend.

Chạy (trong thư mục backend):
    venv\\Scripts\\python -m app.scripts.generate_spelling_clips                 # mọi từ đã duyệt
    venv\\Scripts\\python -m app.scripts.generate_spelling_clips --lesson 12     # chỉ một bài học
    venv\\Scripts\\python -m app.scripts.generate_spelling_clips --regenerate    # tạo lại cả mảnh đã có
    venv\\Scripts\\python -m app.scripts.generate_spelling_clips --dry-run       # chỉ liệt kê mảnh
"""
import argparse
import asyncio
import logging
import sys

from app.core.database import SessionLocal
from app.models.spelling_clip import SpellingClip
from app.models.vocabulary import Vocabulary
from app.service.spelling_clip_service import SpellingClipService, collect_clip_texts


def select_words(db, lesson_id=None, include_pending=False) -> list[str]:
    query = db.query(Vocabulary.word)
    if lesson_id is not None:
        query = query.filter(Vocabulary.lesson_id == lesson_id)
    if not include_pending:
        query = query.filter(Vocabulary.approval_status == "approved")
    return [word for (word,) in query.order_by(Vocabulary.lesson_id.asc(), Vocabulary.id.asc()).all()]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Tạo audio cho kho âm đánh vần dùng chung.")
    parser.add_argument("--lesson", type=int, help="Chỉ các từ của một bài học")
    parser.add_argument("--all", action="store_true", help="Gồm cả từ chưa duyệt")
    parser.add_argument("--regenerate", action="store_true", help="Tạo lại cả mảnh đã có audio")
    parser.add_argument("--delay", type=float, default=1.0, help="Số giây nghỉ giữa các mảnh (mặc định 1)")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ liệt kê các mảnh, không tạo")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    db = SessionLocal()
    db.get_bind().echo = False
    try:
        words = select_words(db, args.lesson, args.all)
        texts = collect_clip_texts(words)
        print(f"{len(words)} từ vựng → {len(texts)} mảnh đánh vần.")
        if args.dry_run:
            existing = {
                row.text: row.status
                for row in db.query(SpellingClip).filter(SpellingClip.text.in_(list(texts))).all()
            } if texts else {}
            for text, kind in sorted(texts.items(), key=lambda item: (item[1], item[0])):
                print(f"  [{kind:8}] {text:12} {existing.get(text, 'chưa có')}")
            return 0
        service = SpellingClipService(delay=args.delay)
        summary = asyncio.run(service.ensure_for_words(db, words, regenerate=args.regenerate))
        print(
            f"Xong: {summary['created']} mảnh mới tạo, {summary['skipped']} mảnh đã có, "
            f"{summary['failed']} mảnh lỗi."
        )
        if summary["failed"]:
            print("Chạy lại lệnh này để thử lại các mảnh lỗi (mảnh đã có sẽ được bỏ qua).")
        return 1 if summary["failed"] else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
