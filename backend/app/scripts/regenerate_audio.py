"""Tạo lại (ghi đè) audio từ vựng đã có — dùng sau khi đổi cách đọc ở TTS Service.

Hệ thống chỉ tự tạo audio cho từ CHƯA có file; đổi tốc độ / cách ngắt khi đánh vần thì các từ cũ
vẫn giữ audio cũ → chạy lệnh này để tạo lại. File được ghi đè tại đúng chỗ cũ (object key giữ nguyên);
từ nào lỗi thì giữ nguyên file cũ.

Cần TTS Service đang chạy (cd text-to-speech && python app.py) và MinIO, database như khi chạy backend.

Chạy (trong thư mục backend):
    venv\Scripts\python -m app.scripts.regenerate_audio                     # audio đánh vần của mọi từ
    venv\Scripts\python -m app.scripts.regenerate_audio --lesson 12         # chỉ một bài học
    venv\Scripts\python -m app.scripts.regenerate_audio --word-id 96 --type normal spelling
    venv\Scripts\python -m app.scripts.regenerate_audio --dry-run           # chỉ liệt kê, không tạo
"""
import argparse
import asyncio
import logging
import sys

from app.core.database import SessionLocal
from app.models.vocabulary import Vocabulary
from app.service.tts_service import AUDIO_TYPES, TTSService


def select_vocabularies(db, lesson_id=None, word_ids=None):
    query = db.query(Vocabulary)
    if lesson_id is not None:
        query = query.filter(Vocabulary.lesson_id == lesson_id)
    if word_ids:
        query = query.filter(Vocabulary.id.in_(word_ids))
    return query.order_by(Vocabulary.lesson_id.asc(), Vocabulary.order.asc(), Vocabulary.id.asc()).all()


async def run(db, vocabularies, audio_types, *, service=None, delay=1.0, retries=2, out=print):
    """Tạo lại lần lượt từng từ; nghỉ `delay` giây giữa các từ (tránh Google TTS báo 429).
    Trả về (số thành công, danh sách (từ, lỗi))."""
    service = service or TTSService()
    done, failed = 0, []
    for index, vocab in enumerate(vocabularies, start=1):
        error = None
        for attempt in range(retries + 1):
            error = await service.regenerate(db, vocab, audio_types)
            if error is None:
                break
            await asyncio.sleep(delay * (attempt + 2))
        if error is None:
            done += 1
            out(f"[{index}/{len(vocabularies)}] OK    #{vocab.id} {vocab.word}")
        else:
            failed.append((vocab, error))
            out(f"[{index}/{len(vocabularies)}] LỖI  #{vocab.id} {vocab.word}: {error}")
        if delay and index < len(vocabularies):
            await asyncio.sleep(delay)
    return done, failed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Tạo lại audio từ vựng đã có (ghi đè).")
    parser.add_argument("--type", nargs="+", choices=AUDIO_TYPES, default=["spelling"],
                        help="Loại audio cần tạo lại (mặc định: spelling)")
    parser.add_argument("--lesson", type=int, help="Chỉ các từ của một bài học")
    parser.add_argument("--word-id", type=int, nargs="+", help="Chỉ các từ có id này")
    parser.add_argument("--delay", type=float, default=1.0, help="Số giây nghỉ giữa các từ (mặc định 1)")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ liệt kê các từ sẽ tạo lại")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    db = SessionLocal()
    db.get_bind().echo = False  # tắt log SQL cho dễ đọc tiến trình
    try:
        vocabularies = select_vocabularies(db, args.lesson, args.word_id)
        print(f"Tạo lại audio {', '.join(args.type)} cho {len(vocabularies)} từ vựng.")
        if args.dry_run:
            for vocab in vocabularies:
                print(f"  #{vocab.id} {vocab.word} (bài {vocab.lesson_id})")
            return 0
        done, failed = asyncio.run(run(db, vocabularies, args.type, delay=args.delay))
        print(f"Xong: {done} thành công, {len(failed)} lỗi.")
        if failed:
            print("Chạy lại riêng các từ lỗi: --word-id " + " ".join(str(v.id) for v, _ in failed))
        return 1 if failed else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
