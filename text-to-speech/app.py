
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import base64
import json
import subprocess
import os
import re
import unicodedata
import uuid
import wave

from flask import (
    Flask,
    Response,
    request,
    jsonify,
    send_file,
    render_template_string
)

from gtts import gTTS
import imageio_ffmpeg


app = Flask(__name__)

# =========================
# FFMPEG CONFIG
# =========================

FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()

print("========== CHECK FFMPEG ==========")
print("FFmpeg:", FFMPEG_PATH)
print("Exists:", os.path.isfile(FFMPEG_PATH))
print("=================================")


# =========================
# VIETNAMESE SPELLING
# =========================

ONSETS = {
    "ngh": "ngờ",
    "ng": "ngờ",
    "nh": "nhờ",
    "kh": "khờ",
    "ph": "phờ",
    "th": "thờ",
    "tr": "trờ",
    "ch": "chờ",
    "gh": "gờ",
    "gi": "giờ",
    "qu": "quờ",

    "b": "bờ",
    "c": "cờ",
    "d": "dờ",
    "đ": "đờ",
    "g": "gờ",
    "h": "hờ",
    "k": "cờ",
    "l": "lờ",
    "m": "mờ",
    "n": "nờ",
    "p": "pờ",
    "r": "rờ",
    "s": "sờ",
    "t": "tờ",
    "v": "vờ",
    "x": "xờ",
}

CODAS = {
    "ch": "chờ",
    "ng": "ngờ",
    "nh": "nhờ",
    "c": "cờ",
    "m": "mờ",
    "n": "nờ",
    "p": "pờ",
    "t": "tờ",
}

VOWELS = {
    "a": "a",
    "ă": "ă",
    "â": "â",
    "e": "e",
    "ê": "ê",
    "i": "i",
    "o": "o",
    "ô": "ô",
    "ơ": "ơ",
    "u": "u",
    "ư": "ư",
    "y": "i",
}

VOWEL_COMBINATIONS = [
    "ươu", "iêu", "yêu", "uôi", "ươi",
    "uya", "uyê", "uây", "oai", "oay",
    "oeo", "oao", "iê", "yê", "uô",
    "ươ", "oa", "oe", "uy", "ai", "ao",
    "au", "ay", "âu", "ây", "eo", "êu",
    "ia", "iu", "oi", "ôi", "ơi", "ua",
    "uâ", "ưa", "ưi", "ưu", "ui",
]

TONE_NAMES = {
    "sắc": "sắc",
    "huyền": "huyền",
    "hỏi": "hỏi",
    "ngã": "ngã",
    "nặng": "nặng",
    "ngang": "",
}


def remove_tone(text):
    """Bỏ dấu thanh, giữ nguyên dấu mũ, râu, trăng."""

    tone_marks = {
        "\u0300",  # huyền
        "\u0301",  # sắc
        "\u0303",  # ngã
        "\u0309",  # hỏi
        "\u0323",  # nặng
    }

    result = []

    for char in unicodedata.normalize("NFD", text):
        if char not in tone_marks:
            result.append(char)

    return unicodedata.normalize("NFC", "".join(result))


def get_tone(word):
    """Xác định thanh điệu."""

    normalized = unicodedata.normalize("NFD", word)

    if "\u0301" in normalized:
        return "sắc"

    if "\u0300" in normalized:
        return "huyền"

    if "\u0309" in normalized:
        return "hỏi"

    if "\u0303" in normalized:
        return "ngã"

    if "\u0323" in normalized:
        return "nặng"

    return "ngang"


STOP_CODAS = {"c", "ch", "p", "t"}  # vần có âm cuối này chỉ mang thanh sắc / nặng
VOWEL_CHARS = set(VOWELS)
ONSETS_BY_LENGTH = sorted(ONSETS, key=len, reverse=True)


def split_rhyme(rhyme):
    """Tách vần thành (phần nguyên âm, âm cuối); phần nguyên âm gồm âm đệm + âm chính
    (+ bán âm cuối i/y/o/u). Trả về None nếu không phải vần tiếng Việt hợp lệ."""
    index = 0
    while index < len(rhyme) and rhyme[index] in VOWEL_CHARS:
        index += 1
    nucleus, coda = rhyme[:index], rhyme[index:]
    if not nucleus or (coda and coda not in CODAS):
        return None
    return nucleus, coda


def split_vietnamese_syllable(word):
    """Tách một tiếng thành (âm đầu, vần không dấu, vần có dấu).

    Vần = âm đệm + âm chính + âm cuối, được đọc liền thành một khối khi đánh vần
    (táo → tờ – ao – tao, không tách a – o). Trả về None nếu không phải tiếng Việt.
    """
    word = unicodedata.normalize("NFC", word.lower())
    plain = remove_tone(word)  # NFC: bỏ thanh không đổi số ký tự → cắt chung chỉ số

    onset = next((item for item in ONSETS_BY_LENGTH if plain.startswith(item)), "")
    start = len(onset)
    # "gì", "gìn": sau "gi" không còn nguyên âm → "i" thuộc vần (giờ – in – gin).
    # "giếng": gi + iê (viết gộp) → vần "iêng" (giờ – iêng – giêng).
    if onset == "gi" and (
        plain[2:].startswith("ê") or not any(ch in VOWEL_CHARS for ch in plain[2:])
    ):
        start = 1

    rhyme, rhyme_toned = plain[start:], word[start:]
    if split_rhyme(rhyme) is None:
        return None
    return onset, rhyme, rhyme_toned


def spell_word(word):
    """Tạo chuỗi hướng dẫn đánh vần một tiếng."""

    return " ".join(spell_word_steps(word))


def spell_word_steps(word):
    """Đánh vần một tiếng theo cách ghép âm tiếng Việt:

    âm đầu → vần → tiếng không dấu → thanh → tiếng có dấu
        cá  → cờ, a, ca, sắc, cá        hoa → hờ, oa, hoa
        táo → tờ, ao, tao, sắc, táo     mèo → mờ, eo, meo, huyền, mèo
    Vần có âm cuối c/ch/p/t luôn mang thanh sắc/nặng nên đọc vần kèm thanh:
        học → hờ, ọc, học               các → cờ, ác, các
    Tiếng không có âm đầu ghép âm chính với âm cuối:
        ăn  → ă, nờ, ăn                 áo  → ao, sắc, áo
    """
    parsed = split_vietnamese_syllable(word)
    if not parsed:
        return [word]

    onset, rhyme, rhyme_toned = parsed
    nucleus, coda = split_rhyme(rhyme)
    syllable = unicodedata.normalize("NFC", word.lower())
    base_syllable = remove_tone(syllable)
    tone = get_tone(syllable)

    steps = []
    if onset:
        steps.append(ONSETS[onset])
        steps.append(rhyme_toned if coda in STOP_CODAS else rhyme)
    elif coda and len(nucleus) == 1:
        steps.extend([VOWELS[nucleus], CODAS[coda]])

    if coda in STOP_CODAS:
        steps.append(syllable)
    else:
        steps.append(base_syllable)
        if tone != "ngang":
            steps.extend([TONE_NAMES[tone], syllable])

    return steps


def process_spelling(text, spell):
    """Chế độ "spell" của /generate và /api/tts: dùng chung quy tắc đánh vần
    của audio từ vựng (không đọc lặp lại nguyên câu sau khi đã đánh vần)."""

    if spell == "spell":
        return build_vietnamese_spelling(text)

    return text


# =========================
# SPELLING TEXT CHO AUDIO TỪ VỰNG
# Dấu CHẤM giữa mọi bước (không dùng dấu phẩy): gTTS tách câu theo dấu câu và nghỉ lâu hơn
# sau dấu chấm → từng bước tách bạch, trẻ nghe rõ cả bước "ghép" (cờ. a. CA. sắc. cá) —
# với dấu phẩy + đọc nhanh, "a, ca" bị nghe dính thành một tiếng "a".
# =========================

SPELLING_STEP_SEPARATOR = ". "

ENGLISH_LETTER_NAMES = {
    "a": "a", "b": "b", "c": "c", "d": "d", "e": "e", "f": "f", "g": "g",
    "h": "h", "i": "i", "j": "j", "k": "k", "l": "l", "m": "m", "n": "n",
    "o": "o", "p": "p", "q": "q", "r": "r", "s": "s", "t": "t", "u": "u",
    "v": "v", "w": "w", "x": "x", "y": "y", "z": "z",
}


def _words_of(text):
    # NFC trước: chuỗi NFD (dấu tổ hợp) bị regex cắt mất dấu ("cá" → "ca").
    return re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text), flags=re.UNICODE)


def build_vietnamese_spelling(text):
    """Đánh vần tiếng Việt theo cách ghép âm (âm đầu, vần, thanh), không đọc từng ký tự.

    "quả táo" → "quờ. a. qua. hỏi. quả. tờ. ao. tao. sắc. táo. quả táo"
    """
    text = unicodedata.normalize("NFC", text)
    syllables = [SPELLING_STEP_SEPARATOR.join(spell_word_steps(word)) for word in _words_of(text)]
    if not syllables:
        return text
    if len(syllables) == 1:
        # Bước cuối của một tiếng đã là chính tiếng đó → không đọc lặp.
        return syllables[0]
    # Đánh vần từng tiếng, sau đó đọc lại nguyên văn cả từ.
    return ". ".join(syllables) + ". " + text


def build_english_spelling(text):
    """Tiếng Anh đánh vần bằng tên chữ cái rồi đọc cả từ: "cat" → "c, a, t. cat"."""
    parts = []
    for word in _words_of(text):
        letters = [ENGLISH_LETTER_NAMES.get(ch, ch) for ch in word.lower()]
        parts.append(", ".join(letters) + ". " + word)
    return ". ".join(parts) if parts else text


SPELLING_BUILDERS = {
    "vi": build_vietnamese_spelling,
    "en": build_english_spelling,
}


def build_spelling_text(text, language):
    builder = SPELLING_BUILDERS.get(language)
    if builder is None:
        raise ValueError(
            f"Chưa hỗ trợ quy tắc đánh vần cho ngôn ngữ '{language}'. "
            "Hãy gửi kèm 'spelling_text'."
        )
    return builder(text)


# =========================
# TTS CORE (dùng chung cho mọi endpoint)
# =========================

class AudioGenerationError(Exception):
    """Lỗi khi tổng hợp hoặc kiểm tra một file audio."""


class AudioConversionError(AudioGenerationError):
    """Lỗi FFmpeg khi chuyển MP3 sang WAV."""


SUPPORTED_LANGUAGES = {"vi", "en"}

# "voice" ánh xạ sang tham số tld của gTTS. "default" = giọng gTTS hiện dùng.
VOICES = {"default": "com"}

OUTPUT_FORMATS = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
}

AUDIO_TYPES = ("spelling", "normal")

MIN_WAV_DURATION_SECONDS = 0.2
MIN_MP3_BYTES = 512


def _synthesize_mp3(text, language="vi", slow=False, voice="default"):
    tts = gTTS(text=text, lang=language, slow=slow, tld=VOICES[voice])
    buffer = BytesIO()
    tts.write_to_fp(buffer)
    return buffer.getvalue()


def _mp3_to_wav(mp3_data, tempo=1.0):
    """MP3 → WAV mono 22050 Hz. tempo != 1 → đổi tốc độ đọc (atempo giữ nguyên cao độ)."""
    tempo_filter = ["-filter:a", f"atempo={tempo}"] if tempo != 1.0 else []
    try:
        result = subprocess.run(
            [
                FFMPEG_PATH,
                "-y", "-hide_banner", "-loglevel", "error",
                "-i", "pipe:0",
                "-vn", *tempo_filter, "-acodec", "pcm_s16le",
                "-ar", "22050", "-ac", "1",
                "-f", "wav", "pipe:1",
            ],
            input=mp3_data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode("utf-8", errors="ignore")
        print("FFmpeg Error:", detail)
        raise AudioConversionError("Lỗi chuyển đổi MP3 sang WAV") from error

    if not result.stdout:
        raise AudioConversionError("FFmpeg không tạo được file WAV")
    return _fix_wav_header(result.stdout)


def _fix_wav_header(data):
    """FFmpeg ghi WAV ra pipe không seek được nên để kích thước RIFF/data = 0xFFFFFFFF.

    Header sai khiến thời lượng sai và bị Backend (MediaStorageService) từ chối →
    ghi lại kích thước thật.
    """
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise AudioConversionError("FFmpeg trả về dữ liệu không phải WAV")
    fixed = bytearray(data)
    fixed[4:8] = (len(data) - 8).to_bytes(4, "little")
    offset = 12
    while offset + 8 <= len(fixed):
        chunk_id = bytes(fixed[offset:offset + 4])
        if chunk_id == b"data":
            fixed[offset + 4:offset + 8] = (len(fixed) - offset - 8).to_bytes(4, "little")
            return bytes(fixed)
        chunk_size = int.from_bytes(fixed[offset + 4:offset + 8], "little")
        offset += 8 + chunk_size + (chunk_size & 1)
    raise AudioConversionError("File WAV thiếu chunk 'data'")


def _change_mp3_tempo(mp3_data, tempo):
    """Đổi tốc độ đọc của MP3 (atempo giữ nguyên cao độ giọng), xuất lại MP3."""
    try:
        result = subprocess.run(
            [
                FFMPEG_PATH,
                "-y", "-hide_banner", "-loglevel", "error",
                "-i", "pipe:0",
                "-vn", "-filter:a", f"atempo={tempo}",
                "-acodec", "libmp3lame", "-b:a", "64k",
                "-f", "mp3", "pipe:1",
            ],
            input=mp3_data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode("utf-8", errors="ignore")
        print("FFmpeg Error:", detail)
        raise AudioConversionError("Lỗi thay đổi tốc độ audio MP3") from error

    if not result.stdout:
        raise AudioConversionError("FFmpeg không tạo được file MP3")
    return result.stdout


def synthesize(text, language="vi", slow=False, output_format="wav", voice="default",
               tempo=1.0):
    """Tạo audio từ văn bản. Trả về bytes theo output_format (wav | mp3).

    tempo: hệ số tốc độ áp lên giọng gTTS (1.0 = giữ nguyên, 1.25 = nhanh hơn 25%).
    """
    try:
        mp3_data = _synthesize_mp3(text, language=language, slow=slow, voice=voice)
    except Exception as error:
        raise AudioGenerationError(f"TTS engine lỗi: {error}") from error

    if not mp3_data:
        raise AudioGenerationError("TTS engine trả về dữ liệu rỗng")
    if output_format == "mp3":
        return mp3_data if tempo == 1.0 else _change_mp3_tempo(mp3_data, tempo)
    return _mp3_to_wav(mp3_data, tempo=tempo)


def validate_audio(data, output_format):
    """Đảm bảo audio có dữ liệu và đúng định dạng. Trả về thông tin file."""
    if not data:
        raise AudioGenerationError("File audio rỗng")

    if output_format == "wav":
        if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            raise AudioGenerationError("Dữ liệu không phải file WAV hợp lệ")
        if int.from_bytes(data[4:8], "little") + 8 != len(data):
            raise AudioGenerationError("Header WAV không khớp kích thước file")
        try:
            with wave.open(BytesIO(data), "rb") as wav_file:
                frames = wav_file.getnframes()
                rate = wav_file.getframerate()
        except (wave.Error, EOFError) as error:
            raise AudioGenerationError(f"File WAV hỏng: {error}") from error
        duration = frames / rate if rate else 0
        if duration < MIN_WAV_DURATION_SECONDS:
            raise AudioGenerationError("File WAV không có nội dung âm thanh")
        return {"size": len(data), "duration": round(duration, 3), "sample_rate": rate}

    if output_format == "mp3":
        is_mp3 = len(data) >= MIN_MP3_BYTES and (
            data.startswith(b"ID3") or (data[0] == 0xFF and data[1] & 0xE0 == 0xE0)
        )
        if not is_mp3:
            raise AudioGenerationError("Dữ liệu không phải file MP3 hợp lệ")
        return {"size": len(data)}

    raise AudioGenerationError(f"Định dạng không hỗ trợ: {output_format}")


# Tốc độ audio từ vựng (hệ số atempo áp lên giọng gTTS):
#   normal  : gTTS thường 1.0x                  → 1.25x  (hệ số 1.25)
#   spelling: gTTS slow ≈ 0.85x (đo thực tế)    → ≈ 1.20x (hệ số 1.4)
#             Trước đây 1.88 (≈ 1.60x): quá nhanh, âm đầu của bước ghép bị nuốt ("a, ca" nghe thành "a").
NORMAL_AUDIO_TEMPO = 1.25
SPELLING_AUDIO_TEMPO = 1.4


def generate_normal_audio(text, language, voice, output_format):
    """Đọc nguyên vẹn từ vựng."""
    return synthesize(text, language=language, slow=False,
                      output_format=output_format, voice=voice,
                      tempo=NORMAL_AUDIO_TEMPO)


def generate_spelling_audio(spelling_text, language, voice, output_format):
    """Đọc đánh vần: giọng slow của gTTS, ngắt rõ giữa các bước (ngắt nằm trong spelling_text)."""
    return synthesize(spelling_text, language=language, slow=True,
                      output_format=output_format, voice=voice,
                      tempo=SPELLING_AUDIO_TEMPO)


AUDIO_GENERATORS = {
    "spelling": generate_spelling_audio,
    "normal": generate_normal_audio,
}

_executor = ThreadPoolExecutor(max_workers=4)


def _run_one(audio_type, source_text, language, voice, output_format):
    """Tạo + kiểm tra một file. Không ném lỗi — trả kết quả có cờ success."""
    try:
        data = AUDIO_GENERATORS[audio_type](source_text, language, voice, output_format)
        info = validate_audio(data, output_format)
        return {"success": True, "data": data, "error": None, **info}
    except Exception as error:
        print(f"[{audio_type}] Audio Error:", str(error))
        return {"success": False, "data": None, "error": str(error) or type(error).__name__}


def generate_vocabulary_audio(text, spelling_text, language, voice, output_format, types):
    """Tạo song song các loại audio được yêu cầu; lỗi của loại này không ảnh hưởng loại kia."""
    sources = {"spelling": spelling_text, "normal": text}
    futures = {
        audio_type: _executor.submit(
            _run_one, audio_type, sources[audio_type], language, voice, output_format
        )
        for audio_type in types
    }
    return {audio_type: future.result() for audio_type, future in futures.items()}

# =========================
# HTML INTERFACE
# =========================

HTML = """
<!DOCTYPE html>
<html lang="vi">

<head>
    <meta charset="UTF-8">
    <meta name="viewport"
          content="width=device-width, initial-scale=1.0">

    <title>Vietnamese Text to Speech</title>

    <style>
        * {
            box-sizing: border-box;
        }

        body {
            margin: 0;
            padding: 40px 16px;
            background: #f4f6f9;
            font-family: Arial, sans-serif;
            color: #222;
        }

        .container {
            max-width: 700px;
            margin: auto;
            padding: 28px;
            background: white;
            border-radius: 14px;
            box-shadow: 0 4px 20px #0000000d;
        }

        h2 {
            margin-top: 0;
        }

        textarea {
            width: 100%;
            min-height: 170px;
            padding: 14px;
            border: 1px solid #ddd;
            border-radius: 8px;
            font-size: 16px;
            resize: vertical;
        }

        label {
            display: block;
            margin-top: 18px;
            margin-bottom: 8px;
            font-weight: bold;
        }

        select, button {
            padding: 12px;
            border-radius: 8px;
            font-size: 15px;
        }

        select {
            width: 100%;
            margin-bottom: 10px;
            border: 1px solid #ddd;
            background: white;
        }

        button {
            width: 100%;
            margin-top: 12px;
            border: none;
            background: #2563eb;
            color: white;
            cursor: pointer;
        }

        button:disabled {
            opacity: .6;
            cursor: wait;
        }

        audio {
            width: 100%;
            margin-top: 20px;
        }

        #download {
            display: none;
            margin-top: 14px;
            color: #2563eb;
            text-decoration: none;
        }

        #status {
            margin-top: 14px;
            color: #555;
        }

        .note {
            font-size: 13px;
            color: #777;
            margin-top: 16px;
        }
    </style>
</head>

<body>

<div class="container">

    <h2>Vietnamese Text to Speech</h2>

    <p>
        Nhập văn bản tiếng Việt để chuyển thành giọng nói.
    </p>

    <label>Nội dung văn bản</label>

    <textarea
        id="text"
        placeholder="Nhập nội dung cần đọc..."
    ></textarea>

    <label>Chế độ đọc</label>

    <select id="spell">
        <option value="normal">
            Không đánh vần
        </option>

        <option value="spell">
            Đánh vần tiếng Việt
        </option>
    </select>

    <label>Tốc độ đọc</label>

    <select id="speed">
        <option value="normal">
            Tốc độ bình thường
        </option>

        <option value="slow">
            Đọc chậm
        </option>
    </select>

    <button id="generate" onclick="generateAudio()">
        Tạo giọng đọc
    </button>

    <p id="status"></p>

    <audio id="audio" controls style="display:none"></audio>

    <a id="download" download="speech.wav">
        Tải file WAV
    </a>

    <p class="note">
        Sử dụng Google TTS (gTTS).
        Cần kết nối Internet.
    </p>

</div>

<script>

async function generateAudio() {

    const text = document.getElementById("text").value.trim();
    const speed = document.getElementById("speed").value;
    const spell = document.getElementById("spell").value;

    const button = document.getElementById("generate");
    const status = document.getElementById("status");
    const audio = document.getElementById("audio");
    const download = document.getElementById("download");

    if (!text) {
        alert("Vui lòng nhập nội dung!");
        return;
    }

    button.disabled = true;
    status.textContent = "Đang tạo giọng đọc...";
    audio.style.display = "none";
    download.style.display = "none";

    try {

        const response = await fetch("/generate", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                text: text,
                speed: speed,
                spell: spell
            })

        });

        if (!response.ok) {

            const error = await response.json();

            throw new Error(
                error.error || "Không thể tạo âm thanh"
            );

        }

        const blob = await response.blob();
        const url = URL.createObjectURL(blob);

        audio.src = url;
        audio.style.display = "block";

        download.href = url;
        download.style.display = "inline-block";

        status.textContent = "Tạo âm thanh thành công!";

    } catch (error) {

        status.textContent = "Lỗi: " + error.message;

    } finally {

        button.disabled = false;

    }

}

</script>

</body>
</html>
"""


# =========================
# HOME ROUTE
# =========================

@app.route("/")
def home():
    return render_template_string(HTML)


# =========================
# GENERATE AUDIO ROUTE
# =========================

@app.route("/generate", methods=["POST"])
def generate():

    try:

        data = request.get_json(silent=True) or {}

        text = str(data.get("text", "")).strip()

        speed = data.get("speed", "normal")
        spell = data.get("spell", "normal")

        # Validate text
        if not text:
            return jsonify({
                "error": "Văn bản không được để trống"
            }), 400

        if len(text) > 4000:
            return jsonify({
                "error": "Văn bản tối đa 4000 ký tự"
            }), 400

        # Validate speed
        if speed not in ["normal", "slow"]:
            return jsonify({
                "error": "Tốc độ không hợp lệ"
            }), 400

        # Validate spelling
        if spell not in ["normal", "spell"]:
            return jsonify({
                "error": "Chế độ đánh vần không hợp lệ"
            }), 400

        # Process text
        processed_text = process_spelling(text, spell)

        print("Original text:", text)
        print("Processed text:", processed_text)
        print("Speed:", speed)
        print("Spell:", spell)

        # 1–2. Generate MP3 bằng Google TTS rồi chuyển sang WAV
        wav_data = synthesize(processed_text, language="vi", slow=(speed == "slow"))

        # 3. Return WAV file
        wav_buffer = BytesIO(wav_data)
        wav_buffer.seek(0)

        return send_file(
            wav_buffer,
            mimetype="audio/wav",
            as_attachment=False,
            download_name="speech.wav"
        )

    except AudioGenerationError as e:

        print("TTS Error:", str(e))

        message = (
            "Lỗi chuyển đổi MP3 sang WAV"
            if isinstance(e, AudioConversionError)
            else "Không thể tạo giọng đọc. Vui lòng thử lại."
        )
        return jsonify({"error": message}), 500

    except Exception as e:

        print("TTS Error:", str(e))

        return jsonify({
            "error": "Không thể tạo giọng đọc. Vui lòng thử lại."
        }), 500


# =========================
# BACKEND API ENDPOINT
# Endpoint chuyên dụng cho Backend FastAPI gọi nội bộ.
# Nhận JSON {text, speed?, spell?}, trả về WAV binary.
# =========================

@app.route("/api/tts", methods=["POST"])
def api_tts():
    """Endpoint cho Backend KidSpeak gọi để tạo audio từ văn bản.

    Request JSON:
        text  (str, bắt buộc): văn bản cần chuyển thành giọng nói
        speed (str, tuỳ chọn): "normal" | "slow" — mặc định "normal"
        spell (str, tuỳ chọn): "normal" | "spell" — mặc định "normal"

    Response:
        200: audio/wav binary
        400: {"error": "..."} khi dữ liệu không hợp lệ
        500: {"error": "..."} khi xảy ra lỗi xử lý
    """
    try:
        data = request.get_json(silent=True) or {}
        text = str(data.get("text", "")).strip()
        speed = data.get("speed", "normal")
        spell = data.get("spell", "normal")

        if not text:
            return jsonify({"error": "Văn bản không được để trống"}), 400
        if len(text) > 4000:
            return jsonify({"error": "Văn bản tối đa 4000 ký tự"}), 400
        if speed not in ("normal", "slow"):
            speed = "normal"
        if spell not in ("normal", "spell"):
            spell = "normal"

        processed_text = process_spelling(text, spell)

        wav_data = synthesize(processed_text, language="vi", slow=(speed == "slow"))

        wav_buffer = BytesIO(wav_data)
        wav_buffer.seek(0)
        return send_file(
            wav_buffer,
            mimetype="audio/wav",
            as_attachment=False,
            download_name="speech.wav",
        )

    except AudioGenerationError as e:
        print("API TTS Error:", str(e))
        message = (
            "Lỗi chuyển đổi MP3 sang WAV"
            if isinstance(e, AudioConversionError)
            else "Không thể tạo giọng đọc. Vui lòng thử lại."
        )
        return jsonify({"error": message}), 500
    except Exception as e:
        print("API TTS Error:", str(e))
        return jsonify({"error": "Không thể tạo giọng đọc. Vui lòng thử lại."}), 500


# =========================
# VOCABULARY AUDIO ENDPOINT
# Tạo đồng thời 2 file: spelling (đánh vần) + normal (đọc thường).
# =========================

MAX_TEXT_LENGTH = 500
MAX_SPELLING_TEXT_LENGTH = 2000


def _validate_vocabulary_request(data):
    """Trả về (params, None) nếu hợp lệ, hoặc (None, thông báo lỗi)."""
    text = str(data.get("text") or "").strip()
    spelling_text = str(data.get("spelling_text") or "").strip()
    language = str(data.get("language") or "vi").strip().lower()
    voice = str(data.get("voice") or "default").strip()
    output_format = str(data.get("output_format") or "wav").strip().lower()
    types = data.get("types") or list(AUDIO_TYPES)

    if not text:
        return None, "'text' không được để trống"
    if len(text) > MAX_TEXT_LENGTH:
        return None, f"'text' tối đa {MAX_TEXT_LENGTH} ký tự"
    if language not in SUPPORTED_LANGUAGES:
        return None, f"'language' phải là một trong {sorted(SUPPORTED_LANGUAGES)}"
    if voice not in VOICES:
        return None, f"'voice' phải là một trong {sorted(VOICES)}"
    if output_format not in OUTPUT_FORMATS:
        return None, f"'output_format' phải là một trong {sorted(OUTPUT_FORMATS)}"
    if (
        not isinstance(types, list)
        or not types
        or any(item not in AUDIO_TYPES for item in types)
    ):
        return None, f"'types' phải là danh sách con của {list(AUDIO_TYPES)}"
    types = [item for item in AUDIO_TYPES if item in types]  # bỏ trùng, giữ thứ tự

    if "spelling" in types and not spelling_text:
        # Không gửi sẵn nội dung đánh vần → tạo theo quy tắc của ngôn ngữ.
        try:
            spelling_text = build_spelling_text(text, language)
        except ValueError as error:
            return None, str(error)
    if len(spelling_text) > MAX_SPELLING_TEXT_LENGTH:
        return None, f"'spelling_text' tối đa {MAX_SPELLING_TEXT_LENGTH} ký tự"

    return {
        "text": text,
        "spelling_text": spelling_text or None,
        "language": language,
        "voice": voice,
        "output_format": output_format,
        "types": types,
    }, None


def _build_metadata(params, results):
    content_type = OUTPUT_FORMATS[params["output_format"]]
    succeeded = [name for name, item in results.items() if item["success"]]
    return {
        "success": bool(succeeded),
        "partial": 0 < len(succeeded) < len(results),
        "format": params["output_format"],
        "content_type": content_type,
        "language": params["language"],
        "voice": params["voice"],
        "text": params["text"],
        "spelling_text": params["spelling_text"],
        "results": {
            name: {
                "success": item["success"],
                "filename": f"{name}.{params['output_format']}" if item["success"] else None,
                "size": item.get("size"),
                "duration": item.get("duration"),
                "error": item["error"],
            }
            for name, item in results.items()
        },
    }


def _multipart_response(metadata, results):
    """multipart/form-data: phần 'metadata' (JSON) + mỗi file thành công một phần nhị phân."""
    boundary = uuid.uuid4().hex
    content_type = metadata["content_type"]
    chunks = [
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="metadata"\r\n'
        "Content-Type: application/json; charset=utf-8\r\n\r\n".encode("utf-8"),
        json.dumps(metadata, ensure_ascii=False).encode("utf-8"),
        b"\r\n",
    ]
    for name, item in results.items():
        if not item["success"]:
            continue
        filename = metadata["results"][name]["filename"]
        chunks += [
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n"
            f"Content-Length: {len(item['data'])}\r\n\r\n".encode("utf-8"),
            item["data"],
            b"\r\n",
        ]
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return Response(
        b"".join(chunks),
        status=200,
        mimetype=f"multipart/form-data; boundary={boundary}",
    )


@app.route("/api/tts/generate-vocabulary", methods=["POST"])
def api_generate_vocabulary():
    """Tạo audio đánh vần + audio đọc thường cho một từ vựng.

    Request JSON:
        text          (str, bắt buộc): nội dung đọc bình thường
        spelling_text (str, tuỳ chọn): nội dung đánh vần đã xử lý; bỏ trống →
                      service tự tạo theo quy tắc đánh vần của 'language'
        language      (str): "vi" (mặc định) | "en"
        voice         (str): "default"
        output_format (str): "wav" (mặc định) | "mp3"
        types         (list, tuỳ chọn): ["spelling", "normal"] — dùng để retry riêng một file

    Query:
        response=multipart (mặc định) | json (file mã hoá base64, tiện xem trên Postman)

    Response:
        200: ít nhất một file thành công (metadata.partial = true nếu chỉ một file)
        400: dữ liệu không hợp lệ
        502: tất cả file đều thất bại — JSON {success: false, results: {...error}}
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "Body phải là JSON object"}), 400

    params, error = _validate_vocabulary_request(data)
    if error:
        return jsonify({"success": False, "error": error}), 400

    try:
        results = generate_vocabulary_audio(**params)
    except Exception as error:  # an toàn: không để endpoint crash
        print("Vocabulary TTS Error:", str(error))
        return jsonify({"success": False, "error": "Lỗi không xác định khi tạo audio"}), 500

    metadata = _build_metadata(params, results)
    print(
        "Vocabulary audio:", params["text"],
        {name: item["success"] for name, item in results.items()},
    )

    if not metadata["success"]:
        return jsonify(metadata), 502

    if request.args.get("response") == "json":
        for name, item in results.items():
            if item["success"]:
                metadata["results"][name]["data_base64"] = base64.b64encode(
                    item["data"]
                ).decode("ascii")
        return jsonify(metadata), 200

    return _multipart_response(metadata, results)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "ffmpeg": os.path.isfile(FFMPEG_PATH)})


# =========================
# RUN SERVER
# =========================

if __name__ == "__main__":

    print("FFmpeg:", FFMPEG_PATH)

    app.run(
        host=os.getenv("TTS_HOST", "127.0.0.1"),
        port=int(os.getenv("TTS_PORT", "5000")),
        debug=False,
        threaded=True,
    )
