// Shared Tailwind class strings for the Local Smart Notebook dark workspace palette.
// Palette:
//   Main Background:    #090D14
//   Sidebar Background: #111827
//   Cards / Panels:     #1B2432
//   Hover / Borders:    #263449
//   Primary Blue:       #3B82F6
//   Primary Text:       #E2E8F0
//   Secondary Text:     #94A3B8

export const inputCls =
  'w-full rounded-lg border border-[#263449] bg-[#090D14] px-3 py-2 text-sm text-[#E2E8F0] placeholder-[#94A3B8]/75 outline-none transition duration-150 focus:border-[#3B82F6] focus:ring-2 focus:ring-[#3B82F6]/25 disabled:opacity-50'

export const btnPrimary =
  'inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#3B82F6] px-3.5 py-2 text-sm font-medium text-white shadow-sm shadow-[#3B82F6]/15 transition duration-150 hover:bg-[#2563EB] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#3B82F6] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer'

export const btnGhost =
  'inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#263449] bg-[#1B2432]/80 px-3 py-1.5 text-sm font-medium text-[#E2E8F0] transition duration-150 hover:border-[#3B82F6]/60 hover:bg-[#263449]/70 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#3B82F6] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer'

export const errorBox =
  'rounded-lg border border-red-500/40 bg-red-950/50 px-3 py-2 text-sm text-red-200'

export const displayFileName = (name) =>
  String(name || '').replace(/\.(pdf|docx|txt|xlsx|xlsm|xls|csv)(?=$|\s*·)/i, '')
