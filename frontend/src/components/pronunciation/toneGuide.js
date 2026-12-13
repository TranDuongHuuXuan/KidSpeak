/**
 * Hình đường thanh điệu (SVG, viewBox 0 0 48 32, trên = giọng cao) và lời gợi ý ngắn cho bé.
 * Khóa thanh khớp backend (app/utils/vietnamese_syllable.py): ngang/huyen/sac/hoi/nga/nang.
 */
export const TONE_GUIDE = {
  ngang: { path: 'M6 16 H42', hint: 'Giọng đều đều, thẳng như con đường.' },
  huyen: { path: 'M6 10 L42 22', hint: 'Giọng đi xuống nhẹ nhàng.' },
  sac: { path: 'M6 24 L42 6', hint: 'Giọng vút lên cao.' },
  hoi: { path: 'M6 10 Q22 32 42 12', hint: 'Giọng xuống rồi vòng lên, như dấu hỏi.' },
  nga: { path: 'M6 18 L18 10 L24 20 L42 4', hint: 'Giọng lên, ngắt một chút rồi vút cao.' },
  nang: { path: 'M6 8 L32 24', dot: { cx: 38, cy: 27 }, hint: 'Giọng rơi xuống thấp và dừng gọn.' },
}

const STOP_CODA = /(ch|c|p|t)$/

/**
 * Vần hiển thị và đọc trên khối vần. Vần có âm cuối c/ch/p/t luôn đọc kèm thanh
 * (học → "ọc"), giống bước đánh vần của TTS service; vần khác đọc không dấu ("an").
 * Backend đã tính sẵn (rhymeSpoken); tự tính khi dữ liệu cũ chưa có trường này.
 */
export function rhymeSpeech(syllable) {
  if (syllable?.rhymeSpoken) return syllable.rhymeSpoken
  if (!syllable?.rhyme) return ''
  return STOP_CODA.test(syllable.rhyme) && syllable.rhymeToned ? syllable.rhymeToned : syllable.rhyme
}
