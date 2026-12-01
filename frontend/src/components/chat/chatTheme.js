// Lớp Tailwind theo giao diện từng khu vực (chuỗi đầy đủ để Tailwind JIT nhận diện).
export const CHAT_THEMES = Object.freeze({
  admin: {
    frame: 'border-slate-200',
    divider: 'border-slate-100',
    canvas: 'bg-slate-50/70',
    activeItem: 'bg-blue-50',
    hoverItem: 'hover:bg-slate-50',
    accent: 'bg-blue-600 text-white hover:bg-blue-700',
    accentText: 'text-blue-600',
    accentSoft: 'bg-blue-50 text-blue-700',
    focus: 'focus:border-blue-400 focus-within:border-blue-400',
    mine: 'rounded-br-md bg-blue-600 text-white',
    theirs: 'rounded-bl-md border border-slate-200 bg-white text-slate-700',
    badge: 'bg-blue-600 text-white',
    heading: 'text-slate-800',
  },
  kids: {
    frame: 'border-amber-100',
    divider: 'border-amber-100',
    canvas: 'bg-[#FFFDF8]',
    activeItem: 'bg-amber-50',
    hoverItem: 'hover:bg-amber-50/60',
    accent: 'bg-kids-cta text-white hover:bg-orange-600',
    accentText: 'text-orange-600',
    accentSoft: 'bg-sky-50 text-sky-800',
    focus: 'focus:border-sky-400 focus-within:border-sky-400',
    mine: 'rounded-br-md bg-sky-500 text-white',
    theirs: 'rounded-bl-md border border-amber-100 bg-white text-slate-700 shadow-sm',
    badge: 'bg-kids-cta text-white',
    heading: 'text-kids-text',
  },
})

export const CHAT_THEME_KEY = Symbol('chatTheme')
