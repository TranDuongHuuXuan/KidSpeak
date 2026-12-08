import logging
import os
import shutil
import subprocess
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path

# pyrefly: ignore[missing-import]
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
# pyrefly: ignore[missing-import]
from fastapi.middleware.cors import CORSMiddleware
# pyrefly: ignore[missing-import]
from dotenv import load_dotenv

from app.services.constrained_scoring import ConstrainedScorer, UnsupportedTextError
from app.services.scoring_engine import score as score_by_text

load_dotenv()
logger = logging.getLogger("kidspeak.ai")

SAMPLE_RATE = int(os.getenv("SAMPLE_RATE", "16000"))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))  # 5 MB
MIN_AUDIO_SECONDS = 0.3
MAX_AUDIO_SECONDS = float(os.getenv("MAX_AUDIO_SECONDS", "15"))
FFMPEG_BINARY = os.getenv("FFMPEG_BINARY") or shutil.which("ffmpeg") or "ffmpeg"
# constrained (mặc định): chấm có ràng buộc bằng CTC · text: cách cũ, so chữ model tự đoán
SCORING_METHOD = os.getenv("SCORING_METHOD", "constrained").strip().lower()

# ── Model wav2vec2 (~1,2 GB): nạp một lần, có khóa để hai request đầu không nạp hai lần ──
# _engine là module stt_service (hoặc đối tượng giả trong test): infer(), encode(), BLANK_ID, UNK_ID
_engine = None
_model_error: str | None = None
_model_lock = threading.Lock()


def get_engine():
    """Trả bộ nhận dạng giọng nói (stt_service); nạp model ở lần gọi đầu."""
    global _engine, _model_error
    with _model_lock:
        if _engine is None:
            try:
                from app.services import stt_service  # import nặng: torch + transformers

                _engine = stt_service
                _model_error = None
            except Exception as exc:  # thiếu thư viện, không tải được model…
                _model_error = str(exc)
                logger.exception("Could not load the speech-to-text model.")
                raise
    return _engine


def _preload_model():
    try:
        get_engine()
    except Exception:
        pass  # lỗi đã ghi log; /health và /score sẽ báo lại


@asynccontextmanager
async def lifespan(_app):
    # Nạp model ở luồng nền: server lên ngay, request đầu không phải chờ nạp nếu đã xong.
    if os.getenv("PRELOAD_MODEL", "1") == "1":
        threading.Thread(target=_preload_model, daemon=True).start()
    yield


app = FastAPI(
    title="KidSpeak AI Service",
    version="1.1.0",
    description="AI Service for KidSpeak - Speech Recognition and Pronunciation Assessment",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {
        "status": "online",
        "service": "KidSpeak AI Service",
        "device": os.getenv("DEVICE", "cpu"),
        "sample_rate": SAMPLE_RATE,
        "weights_dir": os.getenv("MODEL_WEIGHTS_DIR", "models/weights"),
        "docs_url": "/docs",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "device": os.getenv("DEVICE", "cpu"),
        "model_loaded": _engine is not None,
        "scoring_method": SCORING_METHOD,
        "model_error": _model_error,
    }


def convert_to_wav(source: Path, target: Path) -> float:
    """Chuyển mọi định dạng trình duyệt ghi được (webm/ogg/mp4/wav…) sang WAV 16 kHz mono.

    Trả về độ dài (giây). Lỗi định dạng → HTTPException 400.
    """
    command = [
        FFMPEG_BINARY, "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source), "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "wav", str(target),
    ]
    try:
        completed = subprocess.run(command, capture_output=True, timeout=30)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail="Máy chủ AI chưa cài ffmpeg.") from exc
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=400, detail="Không xử lý được file ghi âm (quá lâu).") from exc
    if completed.returncode != 0 or not target.exists():
        raise HTTPException(status_code=400, detail="File ghi âm không đúng định dạng âm thanh.")

    import soundfile as sf

    info = sf.info(str(target))
    return info.frames / float(info.samplerate or SAMPLE_RATE)


@app.post("/score")
def score_endpoint(
    file: UploadFile = File(..., description="Bản ghi âm của học sinh (webm, ogg, wav, mp3…)."),
    target_word: str = Form(..., min_length=1, max_length=200, description="Từ chuẩn cần đọc."),
):
    """Chấm phát âm: ffmpeg → WAV 16 kHz → wav2vec2 → chấm có ràng buộc âm đầu / vần / thanh (CTC)."""
    target_word = target_word.strip()
    if not target_word:
        raise HTTPException(status_code=400, detail="Thiếu từ chuẩn để chấm.")

    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="File ghi âm trống.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File ghi âm quá lớn.")

    try:
        engine = get_engine()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Mô hình nhận dạng giọng nói chưa sẵn sàng.") from exc

    with tempfile.TemporaryDirectory(prefix="kidspeak-score-") as workdir:
        source = Path(workdir) / "input"
        wav = Path(workdir) / "input.wav"
        source.write_bytes(data)
        duration = convert_to_wav(source, wav)
        if duration < MIN_AUDIO_SECONDS:
            raise HTTPException(status_code=400, detail="Bản ghi quá ngắn, con đọc lại nhé.")
        if duration > MAX_AUDIO_SECONDS:
            raise HTTPException(status_code=400, detail=f"Bản ghi dài quá {int(MAX_AUDIO_SECONDS)} giây.")
        log_probs, text, confidence = engine.infer(str(wav))
        import soundfile as sf

        audio, audio_rate = sf.read(str(wav), dtype="float32")  # để đo cao độ khi chấm thanh điệu

    result = None
    if SCORING_METHOD == "constrained":
        try:
            scorer = ConstrainedScorer(engine.encode, engine.BLANK_ID, getattr(engine, "UNK_ID", None))
            result = scorer.score(log_probs, target_word, text, audio=audio, sample_rate=audio_rate)
        except UnsupportedTextError:
            logger.info("Fallback to text scoring for %r", target_word)
    if result is None:
        result = score_by_text(target_word, text, confidence)
        result["phuong_phap"] = "so_chu"
    result["thoi_luong_giay"] = round(duration, 2)
    return result
