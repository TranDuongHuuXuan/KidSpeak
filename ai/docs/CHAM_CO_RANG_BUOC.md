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
| Âm đầu | 24 phương án: 23 âm đầu tiếng Việt + không có âm đầu | lón, són, xón, tón, chón… |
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

## 3. Bổ trợ thanh điệu bằng cao độ giọng (F0)

wav2vec2 nhầm thanh nhiều nhất (hỏi ↔ huyền, huyền ↔ ngang). Thanh điệu thực chất là **đường cao độ của giọng**,
nên đo trực tiếp cao độ rồi kết hợp với wav2vec2:

1. **Đo F0** mỗi 10 ms bằng thuật toán YIN (`pitch.py`, chỉ dùng numpy), dải 70–600 Hz phủ cả giọng trẻ em.
2. **Xác định từng tiếng nằm ở đâu** trong bản ghi bằng căn chỉnh CTC cưỡng bức trên đầu ra wav2vec2 đã có
   (`ctc_align.py`, thuật toán Viterbi) — không chạy thêm model.
3. **Đặc trưng đường giọng** mỗi tiếng (`tone_pitch.py`), tính bằng nửa cung so với cao độ trung vị của chính người
   đọc (nên không phụ thuộc giọng cao / thấp): hình dạng 5 điểm, độ dốc, độ cong, vị trí và độ sâu điểm trũng (thanh
   hỏi), bước nhảy cao độ (thanh ngã), tỉ lệ khung có giọng và năng lượng cuối tiếng (thanh nặng tắt gắt), độ dài.
4. **Phân loại 6 thanh** bằng Gaussian Naive Bayes, học từ chính audio mẫu của hệ thống (nhãn thanh lấy từ chữ viết):
   `tools/train_tone_model.py` → `app/services/tone_model.json`.
5. **Kết hợp**: log P(thanh) = log P_wav2vec2 + w · log P_cao_độ, chuẩn hóa lại trên các thanh ứng viên. w = 0,6
   chọn bằng kiểm định chéo.

Kiểm định chéo **leave-one-word-out** (mỗi từ được đánh giá bằng mô hình KHÔNG học từ chính từ đó), 238 tiếng:

| Trên từng tiếng | Chỉ wav2vec2 | wav2vec2 + cao độ (w = 0,6) |
|---|---|---|
| Chỉ dùng cao độ: đoán đúng thanh (6 lớp) | — | 80,3% |
| Đoán đúng thanh | 86,6% | **95,0%** |
| Đọc đúng thanh nhưng bị báo sai | 10,5% | **3,4%** |
| Đọc sai thanh được phát hiện | 96,1% | **98,5%** |

## 4. Kết quả đo ở mức từ

Dữ liệu: **146 audio đọc mẫu thật** của hệ thống (giọng gTTS, từ 1–4 tiếng). Mỗi audio được chấm với:
chính từ đó (đọc đúng); một từ chỉ khác **thanh** / **âm đầu** / **vần** ở một tiếng (giả lập bé đọc sai đúng một thành
phần); và một từ khác hẳn. Cột "+ cao độ" dùng bộ phân loại thanh không học từ đang chấm (leave-one-word-out).

| Chỉ số | Cách cũ (so chữ) | Ràng buộc | Ràng buộc + cao độ |
|---|---|---|---|
| Đọc đúng: điểm trung bình | 78,4 | 87,7 | **89,4** |
| Đọc đúng: đạt ≥ 50 điểm | 86,3% | 93,2% | **95,9%** |
| Đọc đúng: đạt ≥ 80 điểm | 62,3% | 77,4% | **78,8%** |
| Đọc đúng: **bị báo lỗi nhầm** | 51,4% | 32,9% | **24,7%** |
| Sai thanh: phát hiện đúng lỗi | 95,2% | 94,5% | **97,3%** |
| Sai âm đầu: phát hiện đúng lỗi | 96,5% | 92,3% | 92,3% |
| Sai vần: phát hiện đúng lỗi | 94,5% | 91,1% | 91,1% |
| Đọc từ khác hẳn: điểm trung bình | 9,9 | 1,3 | **1,2** |

**Nhận xét:**
- Báo lỗi nhầm khi đọc đúng giảm hơn một nửa so với cách cũ (51,4% → 24,7%).
- Thêm cao độ cải thiện cả hai chiều với thanh điệu: báo nhầm giảm, phát hiện lỗi thanh tăng. Âm đầu và vần không đổi
  (đúng như thiết kế — cao độ chỉ dùng cho thanh).
- Ngưỡng báo lỗi 0,25 chọn bằng cách quét 0,05 → 0,5. Ngưỡng thấp hơn thì báo nhầm ít hơn nhưng bỏ sót lỗi nhiều
  hơn. Chỉnh bằng biến môi trường `SCORING_ERROR_THRESHOLD`.

## 5. Giới hạn

- **Model âm học là giới hạn trên** với âm đầu và vần: khi wav2vec2 nghe rất chắc chắn một âm khác (P(đúng) < 0,1)
  thì vẫn báo lỗi, ví dụ audio mẫu "vàng" được nghe thành "vàn", "trâu" thành "châu". Báo nhầm còn lại chủ yếu nằm ở
  âm đầu và vần.
- **Một giọng duy nhất**: bộ phân loại thanh học và đánh giá trên cùng giọng gTTS (giọng Bắc, người lớn). Kiểm định
  chéo theo từ tránh "học tủ" từ, nhưng chưa chứng minh được với giọng khác. Thanh ngã chỉ có 5 mẫu, hỏi 14 mẫu.
- **Giọng trẻ em và phương ngữ**: chưa có bản ghi thật của trẻ. Giọng Nam đọc hỏi / ngã gần như nhau.
- Lỗi "giả lập" chỉ là đổi chữ của từ chuẩn; bé thật có thể sai nhiều thành phần cùng lúc.

## 6. Hướng tiếp theo

1. Thu bản ghi giọng trẻ em (có sự đồng ý của phụ huynh), học lại bộ phân loại thanh và hiệu chỉnh các ngưỡng:
   chạy lại `tools/train_tone_model.py` với manifest mới.
2. Tùy chọn chấp nhận hỏi / ngã như nhau cho giọng miền Nam.
3. Tinh chỉnh (fine-tune) wav2vec2 trên giọng trẻ em để giảm báo nhầm âm đầu / vần.

## 7. Chạy lại đánh giá và học lại bộ phân loại thanh

```powershell
cd ai
# Học bộ phân loại thanh + kiểm định chéo (ghi app/services/tone_model.json)
py -3.14 -m tools.train_tone_model <manifest.json> --cache dac_trung.json
# So sánh 3 cách chấm ở mức từ
py -3.14 -m tools.evaluate_scoring <manifest.json> --out ket_qua.json --tone-cache dac_trung.json
```

`manifest.json` là danh sách `[{"id", "word", "path"}]` của các file audio đọc đúng từ `word`.

## 8. Cấu hình

| Biến môi trường | Mặc định | Ý nghĩa |
|---|---|---|
| `SCORING_METHOD` | `constrained` | `text` để dùng lại cách so chữ cũ |
| `SCORING_ERROR_THRESHOLD` | `0.25` | P(đúng) dưới ngưỡng này mới báo lỗi |
| `SCORING_FULL_CREDIT_AT` | `0.5` | P(đúng) từ ngưỡng này được trọn điểm thành phần |
| `SCORING_PITCH_WEIGHT` | `0.6` | Trọng số cao độ khi chấm thanh; `0` để tắt |

Từ chuẩn có ký tự model không biết (chữ nước ngoài, ký hiệu) thì tự quay về cách so chữ cũ. Thiếu file
`tone_model.json` hoặc không đo được cao độ (bản ghi quá ngắn, tiếng thì thầm) thì chỉ dùng wav2vec2.
