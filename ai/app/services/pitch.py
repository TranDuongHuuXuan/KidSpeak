"""Đo cao độ giọng (F0) bằng thuật toán YIN — chỉ dùng numpy.

de Cheveigné & Kawahara (2002), "YIN, a fundamental frequency estimator for speech and music".
Dải 70–600 Hz phủ giọng người lớn lẫn trẻ em (trẻ thường 250–400 Hz).
"""
import numpy as np

HOP_SECONDS = 0.01


def yin(audio: np.ndarray, sample_rate: int = 16000, fmin: float = 70.0, fmax: float = 600.0,
        frame_seconds: float = 0.04, hop_seconds: float = HOP_SECONDS, threshold: float = 0.15):
    """Trả (f0, periodicity, rms) theo từng khung hop_seconds.

    f0: Hz, NaN khi không có giọng (lặng / âm vô thanh); periodicity: 1 − d'(τ) ∈ [0, 1].
    """
    audio = np.asarray(audio, dtype=np.float64)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    window = int(frame_seconds * sample_rate)
    hop = int(hop_seconds * sample_rate)
    tau_min = max(2, int(sample_rate / fmax))
    tau_max = min(window - 1, int(sample_rate / fmin))
    padded = np.concatenate([audio, np.zeros(window + tau_max)])
    n_frames = max(1, 1 + (len(audio) - window) // hop) if len(audio) >= window else 1

    f0 = np.full(n_frames, np.nan)
    periodicity = np.zeros(n_frames)
    rms = np.zeros(n_frames)
    fft_size = 1 << int(np.ceil(np.log2(window + tau_max + 1)))
    for i in range(n_frames):
        start = i * hop
        frame = padded[start:start + window + tau_max]
        x = frame[:window]
        rms[i] = np.sqrt(np.mean(x * x))
        # d(τ) = Σx_j² + Σx_{j+τ}² − 2Σx_j·x_{j+τ}  (tính tương quan chéo bằng FFT)
        spectrum_a = np.fft.rfft(frame, fft_size)
        spectrum_b = np.fft.rfft(x, fft_size)
        cross = np.fft.irfft(spectrum_a * np.conj(spectrum_b), fft_size)[: tau_max + 1]
        squares = np.concatenate([[0.0], np.cumsum(frame * frame)])
        energy_x = squares[window]
        energy_shift = squares[np.arange(tau_max + 1) + window] - squares[np.arange(tau_max + 1)]
        diff = energy_x + energy_shift - 2 * cross
        diff[0] = 0.0
        # Hàm hiệu chuẩn hóa tích lũy (CMND)
        cumulative = np.cumsum(diff[1:])
        cmnd = np.ones(tau_max + 1)
        cmnd[1:] = diff[1:] * np.arange(1, tau_max + 1) / np.maximum(cumulative, 1e-12)

        candidates = np.where(cmnd[tau_min:tau_max] < threshold)[0]
        if candidates.size:
            tau = tau_min + candidates[0]
            while tau + 1 < tau_max and cmnd[tau + 1] < cmnd[tau]:
                tau += 1
        else:
            tau = tau_min + int(np.argmin(cmnd[tau_min:tau_max]))
            if cmnd[tau] > 0.35:  # không đủ tuần hoàn → không có giọng
                periodicity[i] = 1 - cmnd[tau]
                continue
        # Nội suy parabol quanh cực tiểu
        if 1 <= tau < tau_max:
            a, b, c = cmnd[tau - 1], cmnd[tau], cmnd[tau + 1]
            denom = a - 2 * b + c
            shift = 0.5 * (a - c) / denom if abs(denom) > 1e-12 else 0.0
        else:
            shift = 0.0
        f0[i] = sample_rate / (tau + shift)
        periodicity[i] = 1 - cmnd[tau]

    # Khung quá nhỏ tiếng (tuyệt đối, hoặc so với khung to nhất của bản ghi) → coi là lặng
    f0[rms < max(1e-4, 0.05 * float(rms.max()))] = np.nan
    return f0, periodicity, rms


def smooth_f0(f0: np.ndarray) -> np.ndarray:
    """Lọc trung vị 5 khung trên phần có giọng + sửa lỗi nhảy quãng tám (gấp đôi / một nửa)."""
    out = f0.copy()
    voiced = ~np.isnan(out)
    if voiced.sum() >= 3:
        median = np.nanmedian(out)
        for factor in (2.0, 0.5):
            wrong = voiced & (np.abs(np.log2(out / (median * factor))) < 0.25)
            out[wrong] = out[wrong] / factor
    idx = np.where(voiced)[0]
    values = out[idx]
    for k, i in enumerate(idx):
        lo, hi = max(0, k - 2), min(len(values), k + 3)
        out[i] = np.median(values[lo:hi])
    return out
