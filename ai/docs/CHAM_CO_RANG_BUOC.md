# Chấm phát âm có ràng buộc (CTC) — phương pháp và kết quả đo

## 1. Vấn đề của cách chấm cũ

Cách cũ (`scoring_engine.py`): wav2vec2 tự "đoán chữ" (greedy decode), sau đó so chữ đoán được với từ chuẩn theo
âm đầu, vần, thanh. Model đoán sai thì bé bị chấm sai, dù bé đọc đúng. Với từ một tiếng đứng riêng (dạng hay gặp
nhất ở KidSpeak) model rất hay đoán lệch: "mèo" → "meo", "tím" → "vín".

## 2. Ý tưởng

Không để model đoán tự do. Ta đã biết bé **cần** đọc từ nào, nên chỉ hỏi model: *trong một tập phương án có kiểm soát,
bản ghi khớp với phương án nào nhất?* Đây là cách đánh giá phát âm có ràng buộc, cùng họ với GOP
(Goodness of Pronunciation) dùng trong các hệ thống luyện phát âm.

Với **từng tiếng** và **từng thành phần**, sinh các phương án chỉ khác đúng thành phần đó:

| Thành phần | Phương án cạnh tranh | Ví dụ với "nón" |
|---|---|---|
| Âm đầu | ~23 âm đầu tiếng Việt (kể cả không có âm đầu) | lón, són, xón, tón, chón… |
| Vần | Đổi một nguyên âm cùng nhóm (a/ă/â, o/ô/ơ, e/ê, u/ư, i/y) hoặc đổi / bỏ phụ âm cuối | nân, nơn, nóng, nóm, nót… |
| Thanh | 6 thanh (tiếng tận cùng p, t, c, ch chỉ có sắc / nặng) | non, nòn, nỏn, nõn, nọn |

Với mỗi phương án, tính log-xác suất model gán cho cả chuỗi bằng **CTC loss** trên cùng một ma trận đầu ra của
wav2vec2 (chỉ chạy model một lần, các phương án tính rất nhanh). Sau đó:

```
P(đúng) = softmax(−NLL)[từ chuẩn]    trên tập {từ chuẩn} ∪ {các phương án}
```

- **Báo lỗi** thành phần khi P(đúng) < 0,25 và phương án khác thắng. Ngưỡng này cho bé hưởng lợi khi model còn
  phân vân. Phương án thắng chính là "con đọc thành…", ví dụ "con đọc thành *lón*".
- **Điểm thành phần** = min(1, P(đúng) / 0,5): từ 0,5 trở lên được trọn điểm.
- **Độ khớp** (phát hiện đọc từ khác hẳn / im lặng): (log P(từ chuẩn) − log P(đường tốt nhất model tự chọn)) / số ký
  tự. Từ −2 trở lên → hệ số 1; từ −5 trở xuống → hệ số 0; ở giữa tuyến tính. Điểm cuối = điểm theo trọng số × hệ số.
- Trọng số giữ như cách cũ: âm đầu 30, vần 40, thanh 30 (tiếng không có âm đầu: vần 60, thanh 40).

Tiếng Việt được chuẩn hóa trước khi đưa vào model (`vn_syllable.py`): âm đầu theo âm (c/k → c, g/gh → g, ng/ngh → ng),
tự sửa chính tả khi ghép (k trước i/e/ê/y, gh/ngh, gi + i…), dấu thanh đặt theo cùng một quy tắc ("hoà" → "hòa")
để từ chuẩn và các phương án được viết thống nhất.

## 3. Kết quả đo

Dữ liệu: **146 audio đọc mẫu thật** của hệ thống (giọng gTTS, từ 1–4 tiếng). Mỗi audio được chấm với:
chính từ đó (đọc đúng); một từ chỉ khác **thanh** / **âm đầu** / **vần** ở một tiếng (giả lập bé đọc sai đúng một thành
phần); và một từ khác hẳn.

| Chỉ số | Cách cũ (so chữ) | Cách mới (ràng buộc) |
|---|---|---|
| Đọc đúng: điểm trung bình | 78,4 | **87,7** |
| Đọc đúng: đạt ≥ 50 điểm | 86,3% | **93,2%** |
| Đọc đúng: đạt ≥ 80 điểm | 62,3% | **77,4%** |
| Đọc đúng: **bị báo lỗi nhầm** | 51,4% | **32,9%** |
| Sai thanh: phát hiện đúng lỗi | 95,2% | 94,5% |
| Sai âm đầu: phát hiện đúng lỗi | 96,5% | 92,3% |
| Sai vần: phát hiện đúng lỗi | 94,5% | 91,1% |
| Đọc từ khác hẳn: điểm < 50 | 97,9% | **100%** |
| Đọc từ khác hẳn: điểm trung bình | 9,9 | **1,3** |

**Nhận xét:**
- Báo lỗi nhầm giảm khoảng 1/3 (51% → 33%), trong khi tỉ lệ phát hiện lỗi thật chỉ giảm 2–4 điểm %.
- Đọc từ khác hẳn bị loại hoàn toàn (điểm trung bình 1,3).
- Ngưỡng 0,25 chọn bằng cách quét 0,05 → 0,5 trên cùng dữ liệu. Ngưỡng thấp hơn thì báo nhầm ít hơn nhưng bỏ sót
  lỗi nhiều hơn (ví dụ 0,1: báo nhầm khoảng 23%, phát hiện khoảng 87%). Chỉnh bằng biến môi trường `SCORING_ERROR_THRESHOLD`.

## 4. Giới hạn

- **Model âm học là giới hạn trên.** Khi chính wav2vec2 nghe rất chắc chắn một âm khác (P(đúng) < 0,1), cách ràng buộc
  cũng báo lỗi. Ví dụ audio mẫu "vàng" được nghe thành "vàn", "trâu" thành "châu". Phần lớn báo nhầm còn lại là
  **thanh điệu** (hỏi ↔ huyền, huyền ↔ ngang).
- **Dữ liệu đo là giọng tổng hợp người lớn**, chưa phải giọng trẻ em thật. Cần thu thêm bản ghi của trẻ để đo lại.
- Lỗi "giả lập" chỉ là đổi chữ của từ chuẩn; bé thật có thể sai nhiều thành phần cùng lúc.

## 5. Hướng tiếp theo

1. Nhận diện **thanh điệu bằng cao độ giọng (F0)** để bổ trợ cho wav2vec2 ở đúng chỗ đang báo nhầm nhiều nhất.
2. Thu bản ghi giọng trẻ em (có sự đồng ý của phụ huynh) để hiệu chỉnh lại các ngưỡng.
3. Tinh chỉnh (fine-tune) wav2vec2 trên giọng trẻ em.

## 6. Chạy lại đánh giá

```powershell
cd ai
py -3.14 -m tools.evaluate_scoring <manifest.json> --out ket_qua.json
```

`manifest.json` là danh sách `[{"id", "word", "path"}]` của các file audio đọc đúng từ `word`.

## 7. Cấu hình

| Biến môi trường | Mặc định | Ý nghĩa |
|---|---|---|
| `SCORING_METHOD` | `constrained` | `text` để dùng lại cách so chữ cũ |
| `SCORING_ERROR_THRESHOLD` | `0.25` | P(đúng) dưới ngưỡng này mới báo lỗi |
| `SCORING_FULL_CREDIT_AT` | `0.5` | P(đúng) từ ngưỡng này được trọn điểm thành phần |

Từ chuẩn có ký tự model không biết (chữ nước ngoài, ký hiệu) thì tự quay về cách so chữ cũ.
