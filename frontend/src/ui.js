// Shared Tailwind class strings for the Monochrome Black, White & Royal Blue theme.
export const inputCls =
  'w-full rounded-lg border border-[#262B38] bg-[#09090B] px-3 py-2 text-sm text-white placeholder-[#9CA3AF] outline-none transition focus:border-[#3B82F6] focus:ring-2 focus:ring-[#3B82F6]/30 disabled:opacity-50'

export const btnPrimary =
  'rounded-lg bg-[#2563EB] px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-[#1D4ED8] focus-visible:outline-2 focus-visible:outline-[#3B82F6] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer'

export const btnGhost =
  'rounded-lg border border-[#262B38] bg-[#14171F] px-3 py-2 text-sm font-medium text-[#F4F4F5] transition hover:border-[#3B82F6] hover:bg-[#161922] hover:text-white disabled:opacity-40 cursor-pointer'

export const errorBox =
  'rounded-lg border border-red-500/50 bg-red-950/60 px-3 py-2 text-sm text-red-100'

export const displayFileName = (name) =>
  String(name || '').replace(/\.(pdf|docx|txt|xlsx|xlsm|xls|csv)(?=$|\s*·)/i, '')
