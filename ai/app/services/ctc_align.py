"""Căn chỉnh cưỡng bức (forced alignment) bằng CTC: ký tự nào của từ chuẩn nằm ở khung nào.

Dùng chính ma trận log-xác suất của wav2vec2 (khung 20 ms), thuật toán Viterbi trên chuỗi
có chèn blank (độ dài 2L + 1). Không cần chạy thêm model.
"""
import numpy as np

FRAME_SECONDS = 0.02  # wav2vec2: 320 mẫu / khung ở 16 kHz


def forced_align(log_probs, tokens: list[int], blank_id: int) -> list[tuple[int, int]] | None:
    """Trả [(khung đầu, khung cuối)] cho từng token; None nếu không căn được (bản ghi quá ngắn)."""
    lp = np.asarray(log_probs, dtype=np.float64)
    n_frames = lp.shape[0]
    n_tokens = len(tokens)
    if n_tokens == 0 or n_frames < n_tokens:
        return None
    states = [blank_id]
    for token in tokens:
        states += [token, blank_id]
    n_states = len(states)
    neg_inf = -1e18
    score = np.full((n_frames, n_states), neg_inf)
    back = np.zeros((n_frames, n_states), dtype=np.int8)  # 0: ở lại, 1: từ s−1, 2: từ s−2
    emit = lp[:, states]
    score[0, 0] = emit[0, 0]
    score[0, 1] = emit[0, 1]
    allow_skip = np.zeros(n_states, dtype=bool)
    for s in range(2, n_states):
        allow_skip[s] = states[s] != blank_id and states[s] != states[s - 2]
    for t in range(1, n_frames):
        stay = score[t - 1]
        prev1 = np.concatenate([[neg_inf], score[t - 1, :-1]])
        prev2 = np.concatenate([[neg_inf, neg_inf], score[t - 1, :-2]])
        prev2 = np.where(allow_skip, prev2, neg_inf)
        stacked = np.stack([stay, prev1, prev2])
        choice = np.argmax(stacked, axis=0)
        score[t] = stacked[choice, np.arange(n_states)] + emit[t]
        back[t] = choice

    end = n_states - 1 if score[-1, n_states - 1] >= score[-1, n_states - 2] else n_states - 2
    if score[-1, end] <= neg_inf / 2:
        return None
    path = np.zeros(n_frames, dtype=np.int64)
    s = end
    for t in range(n_frames - 1, -1, -1):
        path[t] = s
        s -= int(back[t, s])

    spans: list[list[int]] = [[-1, -1] for _ in range(n_tokens)]
    for t, s in enumerate(path):
        if s % 2 == 1:  # trạng thái lẻ = token thật
            k = s // 2
            if spans[k][0] < 0:
                spans[k][0] = t
            spans[k][1] = t
    if any(a < 0 for a, _ in spans):
        return None
    return [(a, b) for a, b in spans]


def syllable_spans(token_spans: list[tuple[int, int]], text: str, n_frames: int,
                   tail_frames: int = 10) -> list[tuple[float, float]]:
    """Từ khung của từng ký tự → khoảng thời gian (giây) của từng tiếng.

    Ranh giới giữa hai tiếng đặt ở giữa ký tự cuối tiếng trước và ký tự đầu tiếng sau
    (ký tự CTC chỉ "nhọn" ở một vài khung nên nguyên âm thường kéo dài sau ký tự cuối).
    """
    words = text.split(" ")
    ranges = []
    position = 0
    for word in words:
        ranges.append((position, position + len(word) - 1))
        position += len(word) + 1  # +1 cho '|'
    first_last = [(token_spans[a][0], token_spans[b][1]) for a, b in ranges]
    spans = []
    for i, (first, last) in enumerate(first_last):
        start = first - 2 if i == 0 else (first_last[i - 1][1] + first) / 2
        end = last + tail_frames if i == len(first_last) - 1 else (last + first_last[i + 1][0]) / 2
        spans.append((max(0, start) * FRAME_SECONDS, min(n_frames, end) * FRAME_SECONDS))
    return spans
