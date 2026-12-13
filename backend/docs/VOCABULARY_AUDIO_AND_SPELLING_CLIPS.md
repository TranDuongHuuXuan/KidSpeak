# Audio từ vựng và kho âm đánh vần

Tài liệu này mô tả đường đi của dữ liệu âm thanh: từ lúc chuyên gia tạo một từ vựng, qua lúc admin duyệt bài
và hệ thống tạo audio, đến lúc học sinh mở trang luyện phát âm và bấm vào từng khối ghép tiếng.

Mọi đường dẫn API trong tài liệu đều có thêm tiền tố `/api`, ví dụ `GET /api/student/lessons/12`.

## 1. Tổng quan

Mỗi từ vựng có hai loại âm thanh:

| Loại | Nội dung | Ở đâu | Dùng cho |
| --- | --- | --- | --- |
| **Audio của từ** | 2 file riêng cho từng từ: đọc đánh vần và đọc bình thường | Cột trong bảng `vocabularies` | Nút "Đọc đánh vần", "Đọc bình thường" |
| **Kho âm đánh vần** | 1 file cho mỗi mảnh: tên âm đầu (`trờ`), vần (`ương`), tên thanh (`huyền`), cả tiếng (`trường`) | Bảng `spelling_clips`, **dùng chung cho mọi từ** | Bấm vào từng khối ghép tiếng |

Kho âm dùng chung vì các mảnh là tập hữu hạn và lặp lại rất nhiều: `trờ` có trong *trường, tre, trâu…*, `huyền`
có trong gần một phần năm số từ. Với dữ liệu hiện tại, 147 từ chỉ cần 259 mảnh (23 âm đầu, 65 vần, 6 thanh,
165 tiếng).

```
 Chuyên gia                Admin                     Backend (nền)                      Học sinh
 ──────────                ─────                     ─────────────                      ────────
 Tạo từ "trường học"  →   Duyệt bài  ──────────→  1. Tạo audio của từng từ        →  Mở trang luyện
 (audio = pending)                                   (spelling.wav, normal.wav)          GET /student/lessons/{id}
                                                  2. Mở bài khi đủ audio                    │
                                                  3. Bổ sung mảnh còn thiếu               Bấm khối "ương"
                                                     vào kho âm (spelling_clips)        → phát spelling-clips/21.wav
```

Các thành phần tham gia:

| Thành phần | Vai trò |
| --- | --- |
| Backend FastAPI (`backend/`) | Lưu dữ liệu, điều phối việc tạo audio, ký URL |
| Text-to-Speech Service (`text-to-speech/app.py`, cổng 5000) | Biến chữ thành file WAV bằng gTTS + FFmpeg. **Cần Internet** |
| MinIO (bucket `kidspeak-media`) | Lưu file WAV |
| PostgreSQL | Lưu trạng thái và object key (đường dẫn file trong MinIO), **không lưu URL** |
| Frontend Vue (`frontend/`) | Hiển thị khối ghép tiếng, phát audio |

## 2. Dữ liệu được lưu

### 2.1. Bảng `vocabularies` (các cột liên quan đến audio)

| Cột | Ý nghĩa |
| --- | --- |
| `word` | Chữ của từ, ví dụ `trường học` |
| `approval_status` | `pending` → `approved` / `rejected` |
| `spelling_audio_status`, `spelling_audio_object_key` | Trạng thái và file của audio đánh vần, ví dụ `vocabularies/96/spelling.wav` |
| `normal_audio_status`, `normal_audio_object_key` | Trạng thái và file của audio đọc thường, ví dụ `vocabularies/96/normal.wav` |
| `audio_status`, `audio_object_key` | Trạng thái **tổng hợp**, giữ để tương thích ngược: `ready` chỉ khi cả hai file đều `ready`; key trỏ tới file đọc thường |
| `audio_error` | Lỗi gần nhất, ví dụ `spelling: TTS engine lỗi: Google TTS 429` |
| `audio_generated_at`, `tts_provider` | Thời điểm tạo, nhà cung cấp (`gtts`) |

Trạng thái của mỗi file: `pending` (chưa tạo) → `generating` (đang tạo) → `ready` (xong) hoặc `failed` (lỗi).

### 2.2. Bảng `spelling_clips` (kho âm đánh vần)

Migration: `backend/alembic/versions/d4b8e2f6a1c3_spelling_clips.py`.

| Cột | Ý nghĩa |
| --- | --- |
| `id` | Khóa chính; cũng là tên file trên MinIO |
| `text` | Chữ của mảnh, chuẩn hóa NFC và viết thường. **Duy nhất**: mỗi chữ chỉ có một dòng |
| `kind` | `initial` / `rhyme` / `tone` / `syllable`: loại gặp đầu tiên (chữ `ăn` vừa là vần vừa là tiếng thì giữ loại đầu) |
| `status` | `pending` → `generating` → `ready` / `failed` |
| `object_key` | `spelling-clips/{id}.wav`. Đặt tên theo id để key luôn là ký tự ASCII |
| `source` | `tts` (tạo tự động) hoặc `recorded` (chuyên gia ghi âm, **không bao giờ bị TTS ghi đè**) |
| `error` | Lỗi gần nhất khi tạo |
| `created_at`, `updated_at` | Thời điểm tạo, cập nhật |

Ví dụ một vài dòng:

| id | text | kind | status | object_key |
| --- | --- | --- | --- | --- |
| 19 | xanh | syllable | ready | spelling-clips/19.wav |
| 20 | xờ | initial | ready | spelling-clips/20.wav |
| 21 | anh | rhyme | ready | spelling-clips/21.wav |
| 22 | ngang | tone | ready | spelling-clips/22.wav |

### 2.3. File trên MinIO

```
kidspeak-media/
├── vocabularies/{vocabulary_id}/spelling.wav   ← audio đánh vần của một từ
├── vocabularies/{vocabulary_id}/normal.wav     ← audio đọc thường của một từ
└── spelling-clips/{clip_id}.wav                ← một mảnh của kho âm
```

Tất cả là WAV mono 22050 Hz. Database chỉ lưu object key; URL tải file được **ký tại thời điểm trả về**
và hết hạn sau `MEDIA_URL_EXPIRY_SECONDS` (mặc định 1800 giây = 30 phút).

## 3. Bước 1: Chuyên gia tạo hoặc sửa từ vựng

**API:** `POST /lessons/{lesson_id}/vocabularies` (tạo), `PUT /lessons/{lesson_id}/vocabularies/{vocab_id}` (sửa).
Code: `VocabularyService.create_vocabulary` và `update_vocabulary` trong `app/service/vocabulary_service.py`.

Khi **tạo** từ, backend chỉ ghi một dòng vào `vocabularies` và **chưa tạo audio nào**:

```
word = "trường học", approval_status = "pending",
audio_status = "pending", spelling_audio_status = "pending", normal_audio_status = "pending"
```

Audio chỉ được tạo sau khi admin duyệt, để không tốn lượt gọi TTS cho từ có thể bị từ chối.

Khi **sửa** từ:
- Từ quay lại `approval_status = "pending"` và phải được duyệt lại.
- Nếu **đổi chữ**, `reset_vocabulary_audio()` đưa cả hai audio về `pending` và xóa file cũ trên MinIO.
- **Kho âm không bị xóa**, vì các mảnh còn được từ khác dùng chung. Mảnh của chữ mới sẽ được bổ sung khi từ được duyệt lại.

Ngay khi tạo hoặc sửa, giao diện của chuyên gia đã có phần tách tiếng (`syllables`) để xem trước. Phần này được
tính lúc trả dữ liệu về, **không lưu vào database** (xem mục 7). Muốn xem trước cách tách một chữ bất kỳ thì gọi
`GET /vocabularies/syllables?word=...`.

## 4. Bước 2: Admin duyệt, hệ thống tạo audio

**API:** `POST /admin/lessons/{lesson_id}/approve`. Code: `approve_lesson` trong
`app/controller/admin_lesson_controller.py`.

1. Bài học chuyển sang `approval_status = "approved"`, các từ đang chờ cũng được duyệt. `is_active` vẫn là
   `False`, nên **học sinh chưa thấy bài**.
2. Admin nhận phản hồi ngay ("Audio đang được tạo tự động ở nền"). Việc tạo audio chạy trong một
   *BackgroundTask* với session database riêng (`_run_tts_background`), gọi
   `TTSService.generate_for_lesson()` trong `app/service/tts_service.py`.

`generate_for_lesson` làm lần lượt các bước 4.1 → 4.4.

### 4.1. Tạo audio của từng từ

Với từng từ của bài, **lần lượt từng từ một** (`_generate_one`):

1. Xác định loại audio còn thiếu: loại nào chưa `ready`, hoặc `ready` nhưng file không còn trên MinIO.
   Không thiếu gì thì bỏ qua.
2. Đặt các loại cần tạo thành `generating` và lưu lại.
3. Gọi TTS Service:
   ```http
   POST http://127.0.0.1:5000/api/tts/generate-vocabulary
   {"text": "trường học", "language": "vi", "voice": "default", "output_format": "wav", "types": ["spelling", "normal"]}
   ```
   TTS Service tự tạo nội dung đánh vần theo quy tắc tiếng Việt:
   `trờ. ương. trương. huyền. trường. hờ. ọc. học. trường học`. Sau đó nó tạo song song hai file:
   - **spelling**: giọng chậm của gTTS, tăng tốc 1.4 lần; dấu chấm giữa các bước tạo khoảng ngắt rõ.
   - **normal**: giọng thường, tăng tốc 1.25 lần.

   Kết quả trả về dạng `multipart/form-data`: một phần `metadata` (JSON) và một phần nhị phân cho mỗi file thành công.
4. Upload từng file lên MinIO (`vocabularies/{id}/spelling.wav`, `.../normal.wav`), rồi đặt trạng thái `ready`
   kèm object key. File nào lỗi thì đặt `failed` và ghi `audio_error`. **Một file lỗi không ảnh hưởng file kia.**
5. Cập nhật trạng thái tổng hợp `audio_status`, `audio_generated_at`, `tts_provider = "gtts"`.

Khi không kết nối được TTS, TTS quá thời gian (`TTS_TIMEOUT_SECONDS`) hoặc trả lỗi 5xx, backend thử lại
`TTS_MAX_RETRIES` lần. Lỗi 4xx thì không thử lại.

### 4.2. Mở bài cho học sinh

`_maybe_activate_lesson`: nếu bài đã được duyệt **và mọi từ đều có đủ 2 file `ready`** thì đặt
`is_active = True`, và bài bắt đầu hiện cho học sinh. Thiếu bất kỳ file nào thì bài chưa mở.

> Kho âm **không** là điều kiện để mở bài. Mảnh nào chưa có audio thì khối đó tạm dùng giọng đọc của
> thiết bị (mục 6), học sinh vẫn học được.

### 4.3. Bổ sung kho âm đánh vần

`SpellingClipService.ensure_for_words()` trong `app/service/spelling_clip_service.py`:

1. **Tách mảnh** của mọi từ trong bài. Ví dụ `trường học`:

   | Tiếng | initial | rhyme | tone | syllable |
   | --- | --- | --- | --- | --- |
   | trường | `trờ` | `ương` | `huyền` | `trường` |
   | học | `hờ` | `ọc` | `nặng` | `học` |

   - Vần có âm cuối c/ch/p/t được đọc **kèm thanh** (`ọc`, không phải `oc`), giống bước đánh vần trong audio của từ.
   - Tiếng không có âm đầu (`ăn`, `áo`) thì không có mảnh `initial`.
   - Tiếng không đúng cấu trúc tiếng Việt (tên riêng, từ mượn như `pizza`) chỉ có mảnh `syllable`.
   - Các mảnh trùng nhau chỉ tính một lần.
2. **Tạo dòng** `pending` cho chữ chưa có trong `spelling_clips`. Nếu hai tiến trình cùng thêm một chữ, ràng buộc
   duy nhất sẽ chặn bản thứ hai; backend đọc lại dòng đã có và đi tiếp.
3. **Chọn mảnh cần tạo audio**: mảnh chưa `ready`, hoặc `ready` nhưng file mất trên MinIO. Bỏ qua mảnh
   `source = "recorded"`, và mảnh đang được tạo dở trong cùng tiến trình.
4. **Tạo từng mảnh**, nghỉ 0,5 giây giữa các lần gọi để Google TTS không báo lỗi 429:
   ```http
   POST http://127.0.0.1:5000/api/tts/generate-vocabulary
   {"text": "ương", "spelling_text": "ương", "types": ["spelling"], ...}
   ```
   Gửi kèm `spelling_text` để TTS **đọc nguyên văn** "ương", không đánh vần lại. Chỉ yêu cầu loại `spelling`,
   nên mảnh dùng **cùng giọng và tốc độ** với nút "Đọc đánh vần". Xong thì upload lên `spelling-clips/{id}.wav`
   và đặt `ready`. Lỗi thì đặt `failed` và ghi `error`.
5. **Không bao giờ ném lỗi ra ngoài**: lỗi của kho âm chỉ được ghi log, không làm hỏng audio của từ hay trạng
   thái duyệt bài. Mảnh `failed` sẽ được thử lại ở lần chạy sau.

Mảnh đã có thì **không tạo lại**. Duyệt một bài mới chỉ tốn lượt gọi TTS cho những mảnh thật sự mới.

### 4.4. Báo lỗi cho chuyên gia

Nếu còn từ có audio `failed`, chuyên gia tạo bài nhận được thông báo kèm danh sách từ lỗi
(`expert_notification_service.audio_failed`).

### 4.5. Các cách khác kích hoạt việc tạo audio

| Thao tác | API | Audio của từ | Kho âm |
| --- | --- | --- | --- |
| Admin duyệt bài | `POST /admin/lessons/{id}/approve` | Mọi từ còn thiếu | Mọi mảnh còn thiếu của bài |
| Admin duyệt một từ | `POST /admin/lessons/{id}/vocabularies/{vid}/approve` | Như trên (chạy lại cho cả bài) | Như trên |
| Admin tạo lại audio cả bài | `POST /admin/lessons/{id}/retry-audio` | Như trên | Như trên |
| Admin tạo lại audio một từ | `POST /admin/lessons/{id}/vocabularies/{vid}/retry-audio` | Loại chưa `ready` của từ đó | Mảnh còn thiếu hoặc lỗi của từ đó |
| Chuyên gia tạo lại audio một từ | `POST /lessons/{id}/vocabularies/{vid}/retry-audio` | Loại chưa `ready` của từ đó | Mảnh còn thiếu hoặc lỗi của từ đó |
| Script tạo lại audio từ | `python -m app.scripts.regenerate_audio` | **Ghi đè** cả file đã có | Không |
| Script bù kho âm | `python -m app.scripts.generate_spelling_clips` | Không | Mảnh còn thiếu (thêm `--regenerate` để ghi đè) |

## 5. Bước 3: Học sinh mở trang luyện phát âm

**API:** `GET /student/lessons/{lesson_id}`. Code: `StudentLessonProgressService.lesson_detail` trong
`app/service/student_lesson_progress_service.py`.

1. Chỉ trả về bài đã duyệt và đang mở (`is_active`), cùng các từ đã duyệt, xếp theo `order`.
2. Với mỗi từ, `_vocab_data` trả về:
   - URL audio của từ (`spelling_audio_url`, `normal_audio_url`), ký từ object key. File chưa `ready` thì trả `null`.
   - `syllables`: kết quả tách tiếng, **tính lại mỗi lần** bằng `analyze_word()`.
   - Số lần luyện, điểm cao nhất, điểm gần nhất, đã hoàn thành chưa.
3. `spelling_clip_service.attach_urls()` gắn URL của kho âm vào từng tiếng. Backend gom mọi mảnh của cả bài vào
   **một truy vấn** `spelling_clips`, chỉ lấy mảnh `ready`, rồi ký URL cục bộ (không hỏi MinIO từng file).

Ví dụ một tiếng trong phản hồi (id của mảnh chỉ để minh họa, URL đã rút gọn):

```json
{
  "text": "học",
  "valid": true,
  "initial": "h",
  "initial_name": "hờ",
  "rhyme": "oc",
  "rhyme_toned": "ọc",
  "rhyme_spoken": "ọc",
  "base": "hoc",
  "tone": "nang",
  "tone_name": "nặng",
  "spelling": ["hờ", "ọc", "học"],
  "initial_audio_url": "http://localhost:9000/kidspeak-media/spelling-clips/31.wav?X-Amz-...",
  "rhyme_audio_url": "http://localhost:9000/kidspeak-media/spelling-clips/32.wav?X-Amz-...",
  "tone_audio_url": "http://localhost:9000/kidspeak-media/spelling-clips/33.wav?X-Amz-...",
  "syllable_audio_url": "http://localhost:9000/kidspeak-media/spelling-clips/30.wav?X-Amz-..."
}
```

Mảnh nào chưa có audio thì URL tương ứng là `null`.

Ở frontend, `normalizeSyllable()` trong `frontend/src/services/studentTopicService.js` đổi các trường này sang
camelCase và gom URL vào `syllable.audio = { initial, rhyme, tone, syllable }`.

## 6. Bước 4: Học sinh bấm nghe

Trang `views/student/StudentPronunciation.vue` có hai khu vực phát âm thanh.

### 6.1. Thông tin từ vựng (`VocabularyInfo.vue`)

| Nút | Nguồn | Khi chưa có file |
| --- | --- | --- |
| Đọc đánh vần | `spelling_audio_url` | Nút bị khóa, hiện "Giọng đánh vần đang được chuẩn bị" |
| Đọc bình thường | `normal_audio_url` | Đọc bằng giọng tiếng Việt của thiết bị |

### 6.2. Hướng dẫn bé phát âm (`PronunciationGuidePanel.vue`)

Mỗi tiếng là một hàng khối: `[âm đầu] + [vần] + [thanh] = [cả tiếng]`, bên dưới là câu gợi ý thanh điệu và
dãy đánh vần (`hờ – ọc – học`).

| Khối | Hiển thị | Bấm vào sẽ đọc | Nguồn audio |
| --- | --- | --- | --- |
| Âm đầu (xanh) | `h` và tên `hờ` | `hờ` | `audio.initial` |
| Vần (vàng) | `ọc` (= `rhyme_spoken`) | `ọc` | `audio.rhyme` |
| Thanh (tím) | Đường SVG của thanh và tên `nặng` | `nặng` | `audio.tone` |
| Cả tiếng (trắng) | `học` 🔊 | `học` | `audio.syllable` |

Khi bé bấm một khối (hàm `speak()`):

1. Dừng âm thanh đang phát. Nếu bấm lại đúng khối đang phát thì chỉ dừng.
2. **Có URL**: phát file WAV của server. Khối nảy nhẹ trong lúc phát; khối thanh vẽ lại đường thanh điệu.
3. **Không có URL**, hoặc file phát lỗi (URL hết hạn, mất mạng, trình duyệt chặn): chuyển sang giọng
   tiếng Việt của thiết bị (`speechSynthesis`, `vi-VN`, tốc độ 0.75).
4. Thiết bị cũng không có giọng tiếng Việt: hiện lời nhắc bé bấm "Đọc đánh vần" ở phía trên.

Đường thanh điệu và câu gợi ý nằm trong `frontend/src/components/pronunciation/toneGuide.js`:

| Thanh | Đường vẽ | Gợi ý cho bé |
| --- | --- | --- |
| ngang | Thẳng ngang | Giọng đều đều, thẳng như con đường. |
| huyền | Đi xuống nhẹ | Giọng đi xuống nhẹ nhàng. |
| sắc | Đi lên | Giọng vút lên cao. |
| hỏi | Xuống rồi vòng lên | Giọng xuống rồi vòng lên, như dấu hỏi. |
| ngã | Lên, gãy, lên cao | Giọng lên, ngắt một chút rồi vút cao. |
| nặng | Rơi xuống, kèm chấm | Giọng rơi xuống thấp và dừng gọn. |

Ô "Khẩu hình" và "Lỗi thường gặp" chỉ hiện khi chuyên gia đã nhập nội dung; không có dữ liệu thì ẩn hẳn.

> Hai nút "Đọc đánh vần" và các khối ghép tiếng dùng **cùng giọng đánh vần** của TTS Service, nên mảnh bé
> nghe khi bấm khối "ọc" giống với đoạn "ọc" trong audio đánh vần của cả từ.

## 7. Quy tắc tách tiếng

Code: `app/utils/vietnamese_syllable.py` (backend) và hàm tương ứng trong `text-to-speech/app.py`. Hai bên phải
giữ **cùng quy tắc**: TTS dùng để tạo audio đánh vần, backend dùng để tách mảnh và hiển thị.

1. Chuẩn hóa NFC, viết thường, tách theo khoảng trắng: mỗi phần là một tiếng.
2. Xác định thanh từ dấu (Unicode NFD): huyền, sắc, hỏi, ngã, nặng; không có dấu là ngang.
3. Âm đầu: so khớp dài nhất trước (`ngh`, `ng`, `nh`, `tr`, `gi`, `qu`… rồi đến một chữ cái). Trường hợp
   đặc biệt: `gì`, `gìn`, `giếng` thì chữ `i` thuộc về vần.
4. Phần còn lại là vần = âm đệm + âm chính + âm cuối (`c`, `ch`, `m`, `n`, `ng`, `nh`, `p`, `t`). Vần không hợp lệ
   thì đánh dấu `valid = false`.
5. Bước đánh vần (`spelling`):
   - Có âm đầu: `âm đầu → vần → tiếng không dấu → thanh → tiếng`, ví dụ `mờ – eo – meo – huyền – mèo`.
   - Vần có âm cuối c/ch/p/t: đọc vần kèm thanh rồi ra tiếng luôn, ví dụ `hờ – ọc – học`.
   - Không có âm đầu: `ă – nờ – ăn`.

## 8. Vận hành

### 8.1. Lần đầu triển khai, hoặc khi đã có bài được duyệt trước đó

Chạy trong thư mục `backend`, khi TTS Service, MinIO và PostgreSQL đều đang chạy:

```powershell
venv\Scripts\alembic upgrade head                                          # tạo bảng spelling_clips
venv\Scripts\python -m app.scripts.generate_spelling_clips --dry-run       # xem trước danh sách mảnh và trạng thái
venv\Scripts\python -m app.scripts.generate_spelling_clips                 # tạo audio cho mọi từ đã duyệt
```

Các tùy chọn của script:

| Tùy chọn | Ý nghĩa |
| --- | --- |
| `--lesson 12` | Chỉ các từ của bài 12 |
| `--all` | Gồm cả từ chưa duyệt |
| `--regenerate` | Tạo lại cả mảnh đã có (sau khi đổi giọng hoặc tốc độ ở TTS Service). Không đụng tới mảnh `recorded` |
| `--delay 1` | Số giây nghỉ giữa các mảnh (mặc định 1) |
| `--dry-run` | Chỉ liệt kê, không tạo |

Mỗi mảnh mất khoảng 1,4 giây (gồm cả thời gian nghỉ). Lần chạy đầu với 259 mảnh mất khoảng 6 phút.
Chạy lại lần nữa thì chỉ tạo những mảnh còn thiếu hoặc bị lỗi.

### 8.2. Đổi giọng hoặc tốc độ đánh vần

Sau khi sửa `SPELLING_AUDIO_TEMPO` hoặc cách ngắt câu trong `text-to-speech/app.py`, chạy cả hai script để
audio của từ và audio của kho âm vẫn khớp nhau:

```powershell
venv\Scripts\python -m app.scripts.regenerate_audio --type spelling
venv\Scripts\python -m app.scripts.generate_spelling_clips --regenerate
```

### 8.3. Kiểm tra nhanh

```sql
SELECT status, count(*) FROM spelling_clips GROUP BY status;        -- mọi mảnh nên ở trạng thái ready
SELECT text, error FROM spelling_clips WHERE status = 'failed';     -- mảnh lỗi và lý do
SELECT word, spelling_audio_status, normal_audio_status, audio_error
FROM vocabularies WHERE audio_status <> 'ready';                    -- từ còn thiếu audio
```

### 8.4. Lỗi thường gặp

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
| --- | --- | --- |
| Bài đã duyệt nhưng học sinh không thấy | Còn từ chưa đủ 2 file audio, nên `is_active = False` | Xem `audio_error`, bấm "Tạo lại audio" |
| `audio_error` hoặc `error` có `Không thể kết nối TTS Service` | TTS Service chưa chạy | `cd text-to-speech && venv\Scripts\activate && python app.py` |
| `Google TTS 429 Too Many Requests` | Gọi gTTS quá dồn dập | Đợi vài phút rồi chạy lại script; tăng `--delay` |
| Khối ghép tiếng đọc bằng giọng máy, không phải giọng server | Mảnh chưa `ready`, hoặc URL hết hạn (trang mở quá 30 phút) | Chạy script bù kho âm; tải lại trang |
| Giọng máy không đọc được tiếng Việt | Máy chưa cài giọng tiếng Việt | Windows: Settings → Time & language → Speech, thêm giọng tiếng Việt |
| Một mảnh đứng riêng đọc nghe không tự nhiên (`ọc`, `ương`) | Giới hạn của gTTS khi đọc một âm tiết rời | Dự kiến: chuyên gia ghi âm đè (`source = recorded`) |

## 9. Tệp mã nguồn liên quan

| Tệp | Nội dung |
| --- | --- |
| `backend/app/models/vocabulary.py` | Bảng `vocabularies` |
| `backend/app/models/spelling_clip.py` | Bảng `spelling_clips` |
| `backend/alembic/versions/d4b8e2f6a1c3_spelling_clips.py` | Migration tạo `spelling_clips` |
| `backend/app/service/vocabulary_service.py` | Tạo, sửa từ; chuyên gia tạo lại audio |
| `backend/app/controller/admin_lesson_controller.py` | Duyệt bài, duyệt từ, tạo lại audio (chạy nền) |
| `backend/app/service/tts_service.py` | Gọi TTS Service, upload MinIO, trạng thái audio của từ, mở bài |
| `backend/app/service/spelling_clip_service.py` | Kho âm: tách mảnh, tạo audio còn thiếu, gắn URL |
| `backend/app/utils/vietnamese_syllable.py` | Tách tiếng tiếng Việt, bước đánh vần |
| `backend/app/service/student_lesson_progress_service.py` | API chi tiết bài cho học sinh |
| `backend/app/scripts/generate_spelling_clips.py` | Script bù hoặc tạo lại kho âm |
| `backend/app/scripts/regenerate_audio.py` | Script tạo lại audio của từ |
| `text-to-speech/app.py` | TTS Service: quy tắc đánh vần, gTTS, FFmpeg, endpoint `/api/tts/generate-vocabulary` |
| `frontend/src/services/studentTopicService.js` | Gọi API học sinh, chuẩn hóa dữ liệu tiếng |
| `frontend/src/components/pronunciation/VocabularyInfo.vue` | Nút "Đọc đánh vần" và "Đọc bình thường" |
| `frontend/src/components/pronunciation/PronunciationGuidePanel.vue` | Khối ghép tiếng, phát audio |
| `frontend/src/components/pronunciation/toneGuide.js` | Đường thanh điệu và câu gợi ý |
| `backend/tests/test_spelling_clip_service.py`, `test_tts_service.py` | Test của backend |
| `frontend/src/components/pronunciation/PronunciationGuidePanel.test.js` | Test của frontend |
