import { useEffect, useMemo, useState } from 'react'
import * as api from '../services/api.js'
import { displayFileName } from '../ui.js'

// In-memory cache & in-flight deduplication so revisiting or syncing titles never re-fetches.
const deckCache = new Map()
const deckInFlight = new Map()

const THEME_STYLES = {
  modern: {
    label: 'Modern',
    canvasBg: 'bg-gradient-to-br from-[#0F1726] via-[#0C1320] to-[#090E18]',
    heroBg: 'bg-gradient-to-br from-[#0D1E26] via-[#0F1726] to-[#090E18]',
    accentText: 'text-teal-300',
    accentBorder: 'border-teal-400/35',
    accentSoftBg: 'bg-teal-500/12',
    bulletDot: 'bg-teal-400',
    barColors: ['#22C1B7', '#FF7A59', '#7C8CFF', '#F5C451', '#B084F5'],
  },
  classic: {
    label: 'Classic',
    canvasBg: 'bg-gradient-to-br from-[#101B30] via-[#0C1424] to-[#090F1C]',
    heroBg: 'bg-gradient-to-br from-[#162B52] via-[#101C35] to-[#0A1120]',
    accentText: 'text-[#93C5FD]',
    accentBorder: 'border-[#3B82F6]/40',
    accentSoftBg: 'bg-[#3B82F6]/14',
    bulletDot: 'bg-[#60A5FA]',
    barColors: ['#3B82F6', '#60A5FA', '#E08A00', '#34D399', '#A78BFA'],
  },
  warm: {
    label: 'Warm',
    canvasBg: 'bg-gradient-to-br from-[#1D1516] via-[#141014] to-[#0D0B10]',
    heroBg: 'bg-gradient-to-br from-[#2C1814] via-[#1C1314] to-[#0F0C10]',
    accentText: 'text-amber-300',
    accentBorder: 'border-amber-400/35',
    accentSoftBg: 'bg-amber-500/12',
    bulletDot: 'bg-amber-400',
    barColors: ['#F59E0B', '#EF6C4D', '#34D399', '#A78BFA', '#FBBF24'],
  },
}

const LAYOUT_LABELS = {
  title: 'Title Slide',
  bullet_points: 'Key Points',
  bullets: 'Key Points',
  two_columns: 'Two Columns',
  comparison: 'Comparison',
  stat_highlight: 'Key Metrics',
  chart: 'Data Chart',
  table: 'Data Table',
  conclusion: 'Conclusion',
}

const RTL_CHAR_RE = /[\u0591-\u07FF\uFB1D-\uFDFD\uFE70-\uFEFC]/

function detectRtl(text, directionOption) {
  if (directionOption === 'rtl') return true
  if (directionOption === 'ltr') return false
  return RTL_CHAR_RE.test(String(text || ''))
}

function formatCellValue(val) {
  if (val == null || val === '') return '—'
  if (typeof val === 'number') {
    if (Number.isInteger(val)) return val.toLocaleString()
    return val.toLocaleString(undefined, { maximumFractionDigits: 2 })
  }
  return String(val)
}

function describeStage(stageRaw, status) {
  if (status === 'PENDING' && (!stageRaw || stageRaw === 'queued')) {
    return { label: 'Queued — waiting for presentation worker…', pct: 10, step: 1 }
  }
  const stage = String(stageRaw || '').trim().toLowerCase()
  if (!stage || stage === 'starting') {
    return { label: 'Preparing presentation generator…', pct: 16, step: 1 }
  }
  const extractMatch = /^extracting\s+(\d+)\/(\d+)/.exec(stage)
  if (extractMatch) {
    const done = Number(extractMatch[1])
    const total = Math.max(1, Number(extractMatch[2]))
    return {
      label: `Reading & extracting source document ${done} of ${total}…`,
      pct: Math.round(20 + (done / total) * 20),
      step: 1,
    }
  }
  if (stage.includes('reading')) {
    return { label: 'Reading source documents & spreadsheets…', pct: 26, step: 1 }
  }
  if (stage.includes('outline')) {
    return { label: 'Designing slide outline & narrative flow…', pct: 46, step: 2 }
  }
  const contentMatch = /^content\s+(\d+)\/(\d+)/.exec(stage)
  if (contentMatch) {
    const done = Number(contentMatch[1])
    const total = Math.max(1, Number(contentMatch[2]))
    return {
      label:
        done === 0
          ? `Writing ${total} grounded slides…`
          : `Writing slide ${done} of ${total}…`,
      pct: Math.round(50 + (done / total) * 28),
      step: 3,
    }
  }
  if (stage.includes('image prompt')) {
    return { label: 'Writing AI slide illustration prompts…', pct: 80, step: 3 }
  }
  const imageMatch = /^images\s+(\d+)\/(\d+)/.exec(stage)
  if (imageMatch) {
    const done = Number(imageMatch[1])
    const total = Math.max(1, Number(imageMatch[2]))
    return {
      label: `Generating AI slide image ${done} of ${total}…`,
      pct: Math.round(82 + (done / total) * 10),
      step: 3,
    }
  }
  if (stage.includes('render')) {
    return { label: 'Rendering PowerPoint (.pptx) slides…', pct: 95, step: 4 }
  }
  if (stage === 'done') {
    return { label: 'Presentation ready', pct: 100, step: 4 }
  }
  return { label: `Generating presentation (${stageRaw})…`, pct: 40, step: 2 }
}

function SlideBulletList({ items, themeStyle, compact = false }) {
  if (!Array.isArray(items) || items.length === 0) return null
  return (
    <ul className={compact ? 'space-y-1.5' : 'space-y-2.5'}>
      {items.map((b, idx) => {
        const text = typeof b === 'string' ? b : b?.text || ''
        if (!text) return null
        return (
          <li
            key={idx}
            className={`flex items-start gap-2.5 ${
              compact ? 'text-xs leading-relaxed' : 'text-[13.5px] leading-[1.65]'
            } text-[#E2E8F0]/95`}
          >
            <span
              aria-hidden="true"
              className={`mt-2 h-1.5 w-1.5 shrink-0 rounded-full ${themeStyle.bulletDot}`}
            />
            <span className="min-w-0 flex-1">{text}</span>
          </li>
        )
      })}
    </ul>
  )
}

function SlideChartVisual({ chart, themeStyle }) {
  if (!chart || !Array.isArray(chart.categories) || !Array.isArray(chart.series) || !chart.series.length) {
    return null
  }

  const colors = themeStyle.barColors
  const categories = chart.categories
  const series = chart.series
  const chartType = chart.chart_type || 'bar'

  const allValues = series.flatMap((s) => (s.values || []).map((v) => Number(v) || 0))
  const maxVal = Math.max(1, ...allValues.map((v) => Math.abs(v)))

  if (chartType === 'pie') {
    const primarySeries = series[0]
    const rawVals = (primarySeries.values || []).map((v) => Math.max(0, Number(v) || 0))
    const total = rawVals.reduce((acc, v) => acc + v, 0) || 1
    const radius = 52
    const circumference = 2 * Math.PI * radius
    let cumulative = 0

    return (
      <div className="rounded-xl border border-[#263449]/90 bg-[#080D16]/85 p-4">
        {chart.title && (
          <p className="mb-3 text-xs font-semibold text-[#E2E8F0]">{chart.title}</p>
        )}
        <div className="flex flex-col sm:flex-row items-center gap-5">
          <svg viewBox="0 0 140 140" className="h-34 w-34 shrink-0 -rotate-90">
            <circle cx="70" cy="70" r={radius} fill="none" stroke="#1E293B" strokeWidth="20" />
            {rawVals.map((val, idx) => {
              const frac = val / total
              const dash = frac * circumference
              const offset = -cumulative * circumference
              cumulative += frac
              return (
                <circle
                  key={idx}
                  cx="70"
                  cy="70"
                  r={radius}
                  fill="none"
                  stroke={colors[idx % colors.length]}
                  strokeWidth="20"
                  strokeDasharray={`${dash} ${circumference}`}
                  strokeDashoffset={offset}
                />
              )
            })}
          </svg>

          <div className="min-w-0 flex-1 grid grid-cols-1 sm:grid-cols-2 gap-2 w-full">
            {categories.map((cat, idx) => {
              const val = rawVals[idx] ?? 0
              const pct = ((val / total) * 100).toFixed(1)
              return (
                <div
                  key={idx}
                  className="flex items-center justify-between gap-2 rounded-lg border border-[#263449]/60 bg-[#0F1726]/70 px-2.5 py-1.5 text-xs"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-xs"
                      style={{ backgroundColor: colors[idx % colors.length] }}
                    />
                    <span className="truncate text-[#E2E8F0]">{cat}</span>
                  </span>
                  <span className="shrink-0 font-mono text-[11px] text-[#94A3B8] tabular-nums">
                    {formatCellValue(val)} ({pct}%)
                  </span>
                </div>
              )
            })}
          </div>
        </div>
        {chart.source && (
          <p className="mt-3 text-[10.5px] text-[#94A3B8]">
            Source: {displayFileName(chart.source)}
          </p>
        )}
      </div>
    )
  }

  if (chartType === 'line') {
    const w = 520
    const h = 190
    const padL = 44
    const padR = 18
    const padT = 16
    const padB = 34
    const plotW = w - padL - padR
    const plotH = h - padT - padB
    const minVal = Math.min(0, ...allValues)
    const span = Math.max(1, maxVal - minVal)

    const xAt = (i) =>
      categories.length <= 1
        ? padL + plotW / 2
        : padL + (i / (categories.length - 1)) * plotW
    const yAt = (v) => padT + plotH - ((v - minVal) / span) * plotH

    return (
      <div className="rounded-xl border border-[#263449]/90 bg-[#080D16]/85 p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          {chart.title && (
            <p className="text-xs font-semibold text-[#E2E8F0]">{chart.title}</p>
          )}
          {series.length > 1 && (
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#94A3B8]">
              {series.map((s, idx) => (
                <span key={s.name} className="inline-flex items-center gap-1.5">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: colors[idx % colors.length] }}
                  />
                  <span>{s.name}</span>
                </span>
              ))}
            </div>
          )}
        </div>

        <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-44 overflow-visible">
          {[0, 0.5, 1].map((t) => {
            const val = minVal + t * span
            const y = yAt(val)
            return (
              <g key={t}>
                <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="#1E293B" strokeDasharray="3 3" />
                <text x={padL - 6} y={y + 3} textAnchor="end" className="fill-[#94A3B8] text-[9px] font-mono">
                  {formatCellValue(Math.round(val * 100) / 100)}
                </text>
              </g>
            )
          })}

          {series.map((s, sIdx) => {
            const color = colors[sIdx % colors.length]
            const pts = (s.values || []).map((v, i) => `${xAt(i)},${yAt(Number(v) || 0)}`).join(' ')
            return (
              <g key={s.name}>
                <polyline
                  fill="none"
                  stroke={color}
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  points={pts}
                />
                {(s.values || []).map((v, i) => (
                  <circle
                    key={i}
                    cx={xAt(i)}
                    cy={yAt(Number(v) || 0)}
                    r="3.4"
                    fill={color}
                  >
                    <title>{`${s.name} (${categories[i]}): ${formatCellValue(v)}`}</title>
                  </circle>
                ))}
              </g>
            )
          })}

          {categories.map((cat, i) => {
            const stride = Math.max(1, Math.ceil(categories.length / 7))
            if (i % stride !== 0 && i !== categories.length - 1) return null
            return (
              <text
                key={i}
                x={xAt(i)}
                y={h - 10}
                textAnchor="middle"
                className="fill-[#94A3B8] text-[9px]"
              >
                {String(cat).slice(0, 12)}
              </text>
            )
          })}
        </svg>

        {chart.source && (
          <p className="mt-1 text-[10.5px] text-[#94A3B8]">
            Source: {displayFileName(chart.source)}
          </p>
        )}
      </div>
    )
  }

  // Default: Horizontal / Grouped Bar Chart (cleanly readable for any category label length)
  return (
    <div className="rounded-xl border border-[#263449]/90 bg-[#080D16]/85 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        {chart.title && (
          <p className="text-xs font-semibold text-[#E2E8F0]">{chart.title}</p>
        )}
        {series.length > 1 && (
          <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#94A3B8]">
            {series.map((s, idx) => (
              <span key={s.name} className="inline-flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-xs"
                  style={{ backgroundColor: colors[idx % colors.length] }}
                />
                <span>{s.name}</span>
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="space-y-2.5">
        {categories.map((cat, cIdx) => (
          <div key={cIdx} className="space-y-1">
            {series.map((s, sIdx) => {
              const val = Number(s.values?.[cIdx]) || 0
              const widthPct = Math.max(2, Math.min(100, (Math.abs(val) / maxVal) * 100))
              return (
                <div key={s.name} className="flex items-center gap-2.5 text-xs">
                  <span
                    title={cat}
                    className="w-28 sm:w-36 shrink-0 truncate text-[#CBD5E1]"
                  >
                    {sIdx === 0 ? cat : ''}
                  </span>
                  <div className="flex-1 h-4.5 rounded-md bg-[#111827] overflow-hidden p-0.5">
                    <div
                      className="h-full rounded-xs transition-all duration-300"
                      style={{
                        width: `${widthPct}%`,
                        backgroundColor: colors[sIdx % colors.length],
                      }}
                    />
                  </div>
                  <span className="w-18 shrink-0 text-right font-mono text-[11px] text-[#E2E8F0] tabular-nums">
                    {formatCellValue(val)}
                  </span>
                </div>
              )
            })}
          </div>
        ))}
      </div>

      {chart.source && (
        <p className="mt-3 text-[10.5px] text-[#94A3B8]">
          Source: {displayFileName(chart.source)}
        </p>
      )}
    </div>
  )
}

function SlideTableVisual({ table }) {
  if (!table || !Array.isArray(table.columns) || !table.columns.length) return null
  return (
    <div className="rounded-xl border border-[#263449]/90 bg-[#080D16]/90 overflow-hidden">
      {table.title && (
        <div className="border-b border-[#263449]/80 bg-[#0F172A] px-3.5 py-2 text-xs font-semibold text-[#E2E8F0]">
          {table.title}
        </div>
      )}
      <div className="custom-scroll overflow-x-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead className="border-b border-[#263449] bg-[#111827] text-[#F1F5F9]">
            <tr>
              {table.columns.map((col, idx) => (
                <th key={idx} className="px-3 py-2 font-semibold whitespace-nowrap">
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[#263449]/55">
            {(table.rows || []).map((row, rIdx) => (
              <tr key={rIdx} className="even:bg-[#111827]/35 hover:bg-[#1B2432]/60">
                {row.map((cell, cIdx) => {
                  const isNum = typeof cell === 'number'
                  return (
                    <td
                      key={cIdx}
                      className={`px-3 py-2 text-[#E2E8F0]/95 ${
                        isNum ? 'font-mono tabular-nums whitespace-nowrap' : ''
                      }`}
                    >
                      {formatCellValue(cell)}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {table.source && (
        <div className="border-t border-[#263449]/60 px-3.5 py-1.5 text-[10.5px] text-[#94A3B8]">
          Source: {displayFileName(table.source)}
        </div>
      )}
    </div>
  )
}

function resolveSlideImageUrl(presentation, slide) {
  const img = slide?.image
  if (!img || img.mode === 'none' || !img.asset_id) return null
  const nbId = presentation?.notebook_id
  const presId = presentation?.id
  if (nbId == null || presId == null) return null
  const rev = presentation?.updated_at ? `?v=${encodeURIComponent(presentation.updated_at)}` : ''
  return `${api.getBaseUrl()}/artifacts/notebook_${nbId}/presentations/presentation_${presId}_images/${encodeURIComponent(img.asset_id)}${rev}`
}

function SlideCanvas({ slide, presentation, deckTitle, audience, totalSlides, themeStyle, directionOption }) {
  if (!slide) return null

  const layout = (slide.layout_type || 'bullet_points').toLowerCase()
  const isHeroTitle = layout === 'title'
  const slideImageUrl = resolveSlideImageUrl(presentation, slide)
  const placement = (slide.image?.placement || (isHeroTitle ? 'right' : 'right')).toLowerCase()
  const isBgImage = Boolean(slideImageUrl && (placement === 'background' || placement === 'full'))
  const hasStats = Array.isArray(slide.stats) && slide.stats.length > 0
  const hasTwoCols =
    layout === 'two_columns' ||
    layout === 'comparison' ||
    (Array.isArray(slide.right_bullets) && slide.right_bullets.length > 0)
  const hasConclusionSteps =
    layout === 'conclusion' || (Array.isArray(slide.next_steps) && slide.next_steps.length > 0)

  const rtl = detectRtl(
    [slide.title, slide.subtitle, ...(slide.bullets || []).map((b) => b?.text || '')].join(' '),
    directionOption
  )

  return (
    <div
      dir={rtl ? 'rtl' : 'ltr'}
      className={`relative overflow-hidden min-h-[270px] sm:min-h-[300px] rounded-xl border border-[#263449] p-5 sm:p-6 flex flex-col justify-between shadow-inner shadow-black/35 ${
        isHeroTitle ? themeStyle.heroBg : themeStyle.canvasBg
      }`}
    >
      {isBgImage && (
        <>
          <img
            src={slideImageUrl}
            alt={slide.image?.alt_text || slide.title || ''}
            className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-28"
          />
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#070B13]/95 via-[#0B1220]/75 to-[#0B1220]/60" />
        </>
      )}

      {/* Top Slide Meta Strip */}
      <div className="relative z-10 flex items-center justify-between gap-2 text-[11px] text-[#94A3B8]">
        <span
          className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[10.5px] font-medium ${themeStyle.accentBorder} ${themeStyle.accentSoftBg} ${themeStyle.accentText}`}
        >
          {LAYOUT_LABELS[layout] || layout.replace(/_/g, ' ')}
        </span>
        <span className="font-mono text-[11px] tabular-nums text-[#94A3B8]">
          {slide.slide_number} / {totalSlides}
        </span>
      </div>

      {/* Main Slide Content */}
      {isHeroTitle ? (
        <div
          className={`relative z-10 my-auto py-5 ${
            slideImageUrl && !isBgImage
              ? 'grid grid-cols-1 md:grid-cols-12 items-center gap-5 text-start'
              : 'text-center space-y-3'
          }`}
        >
          <div className={slideImageUrl && !isBgImage ? 'md:col-span-7 space-y-3' : 'space-y-3'}>
            <h3 className="text-xl sm:text-2xl font-bold tracking-tight text-white leading-snug">
              {slide.title || deckTitle}
            </h3>
            {slide.subtitle && (
              <p
                className={`${
                  slideImageUrl && !isBgImage ? '' : 'mx-auto max-w-2xl'
                } text-sm sm:text-[15px] text-[#CBD5E1] leading-relaxed`}
              >
                {slide.subtitle}
              </p>
            )}
            {slide.bullets?.length > 0 && (
              <div className={`${slideImageUrl && !isBgImage ? '' : 'mx-auto max-w-xl'} pt-2 text-start`}>
                <SlideBulletList items={slide.bullets} themeStyle={themeStyle} />
              </div>
            )}
            {audience && (
              <p className="pt-2 text-xs text-[#94A3B8]">
                Prepared for <span className="font-medium text-[#CBD5E1]">{audience}</span>
              </p>
            )}
          </div>

          {slideImageUrl && !isBgImage && (
            <div className="md:col-span-5">
              <div className="overflow-hidden rounded-xl border border-[#263449] bg-[#080D16]/80 shadow-lg shadow-black/40">
                <img
                  src={slideImageUrl}
                  alt={slide.image?.alt_text || slide.title || 'Slide illustration'}
                  className="h-44 sm:h-52 w-full object-cover"
                  loading="lazy"
                />
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="relative z-10 my-auto py-3.5 space-y-4">
          <div>
            <h3 className="text-base sm:text-[18px] font-semibold tracking-tight text-white leading-snug">
              {slide.title}
            </h3>
            {slide.subtitle && (
              <p className="mt-1 text-xs sm:text-[13px] text-[#94A3B8]">{slide.subtitle}</p>
            )}
          </div>

          {slideImageUrl && !isBgImage && placement === 'top' && (
            <div className="overflow-hidden rounded-xl border border-[#263449] bg-[#080D16]/80">
              <img
                src={slideImageUrl}
                alt={slide.image?.alt_text || slide.title || 'Slide illustration'}
                className="h-40 w-full object-cover"
                loading="lazy"
              />
            </div>
          )}

          {/* Stat Highlight KPI Cards */}
          {hasStats && (
            <div
              className={`grid gap-3 ${
                slide.stats.length === 1
                  ? 'grid-cols-1'
                  : slide.stats.length === 2
                    ? 'grid-cols-1 sm:grid-cols-2'
                    : 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3'
              }`}
            >
              {slide.stats.map((st, idx) => (
                <div
                  key={idx}
                  className={`rounded-xl border p-3.5 bg-[#090F1A]/80 ${themeStyle.accentBorder}`}
                >
                  <p className={`text-xl sm:text-2xl font-bold tracking-tight tabular-nums ${themeStyle.accentText}`}>
                    {st.value}
                  </p>
                  <p className="mt-1 text-xs font-semibold text-[#E2E8F0]">{st.label}</p>
                  {st.note && (
                    <p className="mt-0.5 text-[11px] text-[#94A3B8] leading-snug">{st.note}</p>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Chart Slide */}
          {slide.chart && <SlideChartVisual chart={slide.chart} themeStyle={themeStyle} />}

          {/* Table Slide */}
          {slide.table && <SlideTableVisual table={slide.table} />}

          {/* Two-Column / Comparison Layout */}
          {hasTwoCols ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              <div className="rounded-xl border border-[#263449]/85 bg-[#090F1A]/65 p-3.5 space-y-2">
                {slide.left_title && (
                  <h4 className={`text-xs font-semibold uppercase tracking-wider ${themeStyle.accentText}`}>
                    {slide.left_title}
                  </h4>
                )}
                <SlideBulletList items={slide.bullets} themeStyle={themeStyle} />
              </div>

              <div className="rounded-xl border border-[#263449]/85 bg-[#090F1A]/65 p-3.5 space-y-2">
                {slide.right_title && (
                  <h4 className={`text-xs font-semibold uppercase tracking-wider ${themeStyle.accentText}`}>
                    {slide.right_title}
                  </h4>
                )}
                <SlideBulletList items={slide.right_bullets} themeStyle={themeStyle} />
              </div>
            </div>
          ) : (
            <div
              className={
                slideImageUrl && !isBgImage && placement !== 'top'
                  ? 'grid grid-cols-1 md:grid-cols-12 items-center gap-4'
                  : ''
              }
            >
              {slideImageUrl && !isBgImage && placement === 'left' && (
                <div className="md:col-span-5">
                  <div className="overflow-hidden rounded-xl border border-[#263449] bg-[#080D16]/80 shadow-md shadow-black/30">
                    <img
                      src={slideImageUrl}
                      alt={slide.image?.alt_text || slide.title || 'Slide illustration'}
                      className="h-44 sm:h-48 w-full object-cover"
                      loading="lazy"
                    />
                  </div>
                </div>
              )}

              <div className={slideImageUrl && !isBgImage && placement !== 'top' ? 'md:col-span-7' : ''}>
                {hasConclusionSteps ? (
                  <div
                    className={`grid gap-3.5 ${
                      slide.next_steps?.length > 0 && !(slideImageUrl && !isBgImage)
                        ? 'grid-cols-1 md:grid-cols-2'
                        : 'grid-cols-1'
                    }`}
                  >
                    {slide.bullets?.length > 0 && (
                      <div className="rounded-xl border border-[#263449]/85 bg-[#090F1A]/65 p-3.5 space-y-2">
                        <h4 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                          Key Takeaways
                        </h4>
                        <SlideBulletList items={slide.bullets} themeStyle={themeStyle} />
                      </div>
                    )}
                    {slide.next_steps?.length > 0 && (
                      <div className={`rounded-xl border p-3.5 space-y-2 bg-[#090F1A]/80 ${themeStyle.accentBorder}`}>
                        <h4 className={`text-xs font-semibold uppercase tracking-wider ${themeStyle.accentText}`}>
                          Next Steps
                        </h4>
                        <SlideBulletList items={slide.next_steps} themeStyle={themeStyle} />
                      </div>
                    )}
                  </div>
                ) : (
                  slide.bullets?.length > 0 && (
                    <SlideBulletList
                      items={slide.bullets}
                      themeStyle={themeStyle}
                      compact={Boolean(slide.chart || slide.table || hasStats)}
                    />
                  )
                )}
              </div>

              {slideImageUrl && !isBgImage && placement !== 'left' && placement !== 'top' && (
                <div className="md:col-span-5">
                  <div className="overflow-hidden rounded-xl border border-[#263449] bg-[#080D16]/80 shadow-md shadow-black/30">
                    <img
                      src={slideImageUrl}
                      alt={slide.image?.alt_text || slide.title || 'Slide illustration'}
                      className="h-44 sm:h-48 w-full object-cover"
                      loading="lazy"
                    />
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Subtle Slide Footer */}
      <div className="relative z-10 pt-2 border-t border-[#263449]/45 flex items-center justify-between gap-2 text-[10.5px] text-[#94A3B8]/80">
        <span className="truncate">{deckTitle}</span>
        {slide.citations?.length > 0 && (
          <span className="shrink-0">
            {slide.citations.length} {slide.citations.length === 1 ? 'source' : 'sources'} cited
          </span>
        )}
      </div>
    </div>
  )
}

export function extractDeckGeneratedTitle(deck) {
  if (!deck) return null
  return (
    deck.presentation_title?.trim() ||
    deck.title?.trim() ||
    deck.slides?.[0]?.title?.trim() ||
    null
  )
}

export function getCachedDeckTitle(presId, updatedAt) {
  if (presId == null) return null
  const cached = deckCache.get(`${presId}:${updatedAt || 'latest'}`)
  return extractDeckGeneratedTitle(cached)
}

export async function fetchPresentationDeckCached(presId, updatedAt) {
  if (presId == null) return null
  const key = `${presId}:${updatedAt || 'latest'}`
  if (deckCache.has(key)) return deckCache.get(key)
  if (deckInFlight.has(key)) return deckInFlight.get(key)
  const req = api
    .getPresentationDeck(presId)
    .then((data) => {
      deckCache.set(key, data)
      return data
    })
    .finally(() => {
      deckInFlight.delete(key)
    })
  deckInFlight.set(key, req)
  return req
}

export default function PresentationCard({
  presentation: initialPresentation,
  presentationId: explicitId,
  fallbackText,
  onMetaResolved,
}) {
  const presId = initialPresentation?.id ?? explicitId ?? null
  const [fetchedPres, setFetchedPres] = useState(null)
  const presentation = initialPresentation || fetchedPres

  const cacheKey = presId != null ? `${presId}:${presentation?.updated_at || 'latest'}` : null
  const [deck, setDeck] = useState(() => (cacheKey ? deckCache.get(cacheKey) || null : null))
  const [deckLoading, setDeckLoading] = useState(false)
  const [deckError, setDeckError] = useState('')

  const [activeIdx, setActiveIdx] = useState(0)
  const [viewMode, setViewMode] = useState('slide') // 'slide' | 'grid'
  const [showNotes, setShowNotes] = useState(false)
  const [showSources, setShowSources] = useState(false)

  // Fetch presentation metadata if message only had presentationId from artifact_path
  useEffect(() => {
    if (initialPresentation || presId == null) return
    let cancelled = false
    api
      .getPresentation(presId)
      .then((p) => {
        if (!cancelled) setFetchedPres(p)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [initialPresentation, presId])

  // Load slide deck JSON automatically once presentation status is COMPLETED
  useEffect(() => {
    if (presId == null || presentation?.status !== 'COMPLETED') return
    const key = `${presId}:${presentation?.updated_at || 'latest'}`
    const cached = deckCache.get(key)
    if (cached) {
      setDeck(cached)
      return
    }

    let cancelled = false
    setDeckLoading(true)
    setDeckError('')
    fetchPresentationDeckCached(presId, presentation?.updated_at)
      .then((data) => {
        if (!cancelled && data) setDeck(data)
      })
      .catch((err) => {
        if (!cancelled) setDeckError(err.message || 'Could not load slide deck preview.')
      })
      .finally(() => {
        if (!cancelled) setDeckLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [presId, presentation?.status, presentation?.updated_at])

  const slides = deck?.slides || []
  const safeIdx = slides.length > 0 ? Math.min(activeIdx, slides.length - 1) : 0
  const currentSlide = slides[safeIdx] || null

  const themeName = (presentation?.options?.theme || 'classic').toLowerCase()
  const themeStyle = THEME_STYLES[themeName] || THEME_STYLES.classic
  const directionOpt = presentation?.options?.direction || 'auto'

  const status = presentation?.status || 'PENDING'
  const isGenerating = status === 'PENDING' || status === 'RUNNING'
  const isFailed =
    status === 'FAILED' || status === 'CANCELLED' || status === 'INTERRUPTED'

  const stageInfo = useMemo(
    () => describeStage(presentation?.stage, status),
    [presentation?.stage, status]
  )

  const handleKeyDown = (e) => {
    if (viewMode !== 'slide' || slides.length <= 1) return
    if (e.key === 'ArrowLeft') {
      e.preventDefault()
      setActiveIdx((i) => Math.max(0, i - 1))
    } else if (e.key === 'ArrowRight') {
      e.preventDefault()
      setActiveIdx((i) => Math.min(slides.length - 1, i + 1))
    }
  }

  // Notify parent header whenever resolved presentation or generated deck title becomes available
  const resolvedGeneratedTitle = useMemo(
    () =>
      deck?.presentation_title?.trim() ||
      deck?.title?.trim() ||
      deck?.slides?.[0]?.title?.trim() ||
      null,
    [deck]
  )

  useEffect(() => {
    if (!onMetaResolved) return
    if (presentation || resolvedGeneratedTitle) {
      onMetaResolved({
        presentation: presentation || null,
        title: resolvedGeneratedTitle,
      })
    }
  }, [onMetaResolved, presentation, resolvedGeneratedTitle])

  // 1) Live Generation Progress State
  if (isGenerating && presId != null) {
    const steps = ['Read sources', 'Outline', 'Write slides', 'Render .pptx']
    return (
      <div className="rounded-xl border border-[#263449] bg-[#0C1320] p-4 sm:p-5 space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#3B82F6]/40 bg-[#2563EB]/15 text-[#60A5FA]">
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#60A5FA] border-t-transparent" />
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-[#E2E8F0]">
                {resolvedGeneratedTitle || presentation?.title || 'Generating Presentation…'}
              </p>
              <p className="text-xs text-[#93C5FD]">{stageInfo.label}</p>
            </div>
          </div>

          <span className="shrink-0 rounded-full border border-[#3B82F6]/35 bg-[#2563EB]/15 px-2.5 py-0.5 font-mono text-[11px] font-medium tabular-nums text-[#93C5FD]">
            {stageInfo.pct}%
          </span>
        </div>

        {/* Smooth Progress Bar */}
        <div className="h-2 w-full overflow-hidden rounded-full bg-[#1B2432]">
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#2563EB] to-[#3B82F6] transition-all duration-500 ease-out"
            style={{ width: `${stageInfo.pct}%` }}
          />
        </div>

        {/* 4-Stage Pipeline Indicator */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-0.5">
          {steps.map((label, idx) => {
            const stepNum = idx + 1
            const done = stageInfo.step > stepNum
            const current = stageInfo.step === stepNum
            return (
              <div
                key={label}
                className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium ${
                  current
                    ? 'border-[#3B82F6]/45 bg-[#2563EB]/15 text-[#93C5FD]'
                    : done
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                      : 'border-[#263449]/70 bg-[#111827]/60 text-[#94A3B8]'
                }`}
              >
                <span className="shrink-0 font-mono text-[10px]">
                  {done ? '✓' : `${stepNum}.`}
                </span>
                <span className="truncate">{label}</span>
              </div>
            )
          })}
        </div>
      </div>
    )
  }

  // 2) Failed / Interrupted State
  if (isFailed) {
    return (
      <div className="rounded-xl border border-red-500/35 bg-red-950/30 p-4 text-xs text-red-200 space-y-1.5">
        <p className="font-semibold text-red-100">
          Presentation {status.toLowerCase()}
        </p>
        <p className="text-red-200/90 leading-relaxed">
          {presentation?.error || fallbackText || 'The presentation could not be generated.'}
        </p>
      </div>
    )
  }

  // 3) Loading Deck Skeleton or Legacy Text Fallback
  if (deckLoading && !deck) {
    return (
      <div className="rounded-xl border border-[#263449] bg-[#0C1320] p-5 flex items-center gap-3 text-xs text-[#94A3B8]">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#3B82F6] border-t-transparent" />
        <span>Loading interactive slide deck…</span>
      </div>
    )
  }

  if (!deck || slides.length === 0) {
    return (
      <div className="space-y-2 text-sm text-[#E2E8F0]">
        {fallbackText && <p className="leading-relaxed">{fallbackText}</p>}
        {deckError && <p className="text-xs text-amber-300">{deckError}</p>}
      </div>
    )
  }

  const deckTitle = resolvedGeneratedTitle || presentation?.title || 'Presentation'

  return (
    <div
      tabIndex={0}
      onKeyDown={handleKeyDown}
      aria-label={`Interactive slide deck: ${deckTitle}`}
      className="space-y-3 outline-none focus-visible:ring-2 focus-visible:ring-[#3B82F6]/50 rounded-xl"
    >
      {/* Deck Controls Sub-Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <span className="rounded-md border border-[#263449] bg-[#0F1726] px-2 py-0.5 text-[11px] font-medium text-[#CBD5E1] tabular-nums">
            {slides.length} {slides.length === 1 ? 'slide' : 'slides'}
          </span>
          <span className="rounded-md border border-[#263449] bg-[#0F1726] px-2 py-0.5 text-[11px] text-[#94A3B8]">
            {themeStyle.label} theme
          </span>
          {deck.target_audience && (
            <span className="hidden sm:inline-block truncate max-w-[220px] rounded-md border border-[#263449]/70 bg-[#0F1726]/70 px-2 py-0.5 text-[11px] text-[#94A3B8]">
              Audience: {deck.target_audience}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {/* View Toggle: Single Slide Player vs. All Slides Grid */}
          <div className="inline-flex rounded-lg border border-[#263449] bg-[#090D14] p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => setViewMode('slide')}
              className={`rounded-md px-2 py-0.5 font-medium transition duration-150 cursor-pointer ${
                viewMode === 'slide'
                  ? 'bg-[#1B2432] text-white'
                  : 'text-[#94A3B8] hover:text-[#E2E8F0]'
              }`}
            >
              Slide
            </button>
            <button
              type="button"
              onClick={() => setViewMode('grid')}
              className={`rounded-md px-2 py-0.5 font-medium transition duration-150 cursor-pointer ${
                viewMode === 'grid'
                  ? 'bg-[#1B2432] text-white'
                  : 'text-[#94A3B8] hover:text-[#E2E8F0]'
              }`}
            >
              Grid ({slides.length})
            </button>
          </div>

          {viewMode === 'slide' && slides.length > 1 && (
            <div className="inline-flex items-center gap-1">
              <button
                type="button"
                disabled={safeIdx === 0}
                onClick={() => setActiveIdx((i) => Math.max(0, i - 1))}
                title="Previous slide (←)"
                aria-label="Previous slide"
                className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#263449] bg-[#111827] text-[#CBD5E1] hover:border-[#3B82F6] hover:text-white disabled:opacity-35 disabled:cursor-not-allowed transition duration-150 cursor-pointer"
              >
                ←
              </button>
              <button
                type="button"
                disabled={safeIdx >= slides.length - 1}
                onClick={() => setActiveIdx((i) => Math.min(slides.length - 1, i + 1))}
                title="Next slide (→)"
                aria-label="Next slide"
                className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#263449] bg-[#111827] text-[#CBD5E1] hover:border-[#3B82F6] hover:text-white disabled:opacity-35 disabled:cursor-not-allowed transition duration-150 cursor-pointer"
              >
                →
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Main Slide View OR All-Slides Grid Overview */}
      {viewMode === 'slide' ? (
        <>
          <SlideCanvas
            slide={currentSlide}
            presentation={presentation}
            deckTitle={deckTitle}
            audience={deck.target_audience}
            totalSlides={slides.length}
            themeStyle={themeStyle}
            directionOption={directionOpt}
          />

          {/* Clickable Horizontal Slide Filmstrip */}
          {slides.length > 1 && (
            <div className="custom-scroll flex items-center gap-1.5 overflow-x-auto pb-1">
              {slides.map((s, idx) => {
                const active = idx === safeIdx
                return (
                  <button
                    key={s.slide_number || idx}
                    type="button"
                    onClick={() => setActiveIdx(idx)}
                    title={`Slide ${s.slide_number}: ${s.title}`}
                    className={`group flex shrink-0 items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-left text-xs transition duration-150 cursor-pointer ${
                      active
                        ? 'border-[#3B82F6] bg-[#3B82F6]/15 text-white font-medium'
                        : 'border-[#263449]/85 bg-[#0F1623]/80 text-[#94A3B8] hover:border-[#3B82F6]/45 hover:text-[#E2E8F0]'
                    }`}
                  >
                    <span
                      className={`font-mono text-[10.5px] tabular-nums ${
                        active ? 'text-[#93C5FD]' : 'text-[#94A3B8]/80'
                      }`}
                    >
                      {s.slide_number}.
                    </span>
                    <span className="max-w-[140px] truncate">{s.title}</span>
                  </button>
                )
              })}
            </div>
          )}

          {/* Speaker Notes & Slide Citations Toggles */}
          {(currentSlide?.speaker_notes || currentSlide?.citations?.length > 0) && (
            <div className="space-y-2 pt-0.5">
              <div className="flex flex-wrap items-center gap-2">
                {currentSlide?.speaker_notes && (
                  <button
                    type="button"
                    onClick={() => setShowNotes((v) => !v)}
                    aria-expanded={showNotes}
                    className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition duration-150 cursor-pointer ${
                      showNotes
                        ? 'border-[#3B82F6]/45 bg-[#2563EB]/15 text-[#93C5FD]'
                        : 'border-[#263449] bg-[#111827]/80 text-[#94A3B8] hover:text-[#E2E8F0]'
                    }`}
                  >
                    <span>{showNotes ? '▾' : '▸'} Speaker Notes</span>
                  </button>
                )}

                {currentSlide?.citations?.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowSources((v) => !v)}
                    aria-expanded={showSources}
                    className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition duration-150 cursor-pointer ${
                      showSources
                        ? 'border-[#3B82F6]/45 bg-[#3B82F6]/15 text-[#93C5FD]'
                        : 'border-[#263449] bg-[#111827]/80 text-[#94A3B8] hover:text-[#E2E8F0]'
                    }`}
                  >
                    <span>
                      {showSources ? '▾' : '▸'} Slide Sources ({currentSlide.citations.length})
                    </span>
                  </button>
                )}
              </div>

              {showNotes && currentSlide?.speaker_notes && (
                <div className="rounded-xl border border-[#263449] border-l-[3px] border-l-[#3B82F6] bg-[#0A101B] px-3.5 py-2.5 text-xs text-[#CBD5E1] leading-relaxed">
                  {currentSlide.speaker_notes}
                </div>
              )}

              {showSources && currentSlide?.citations?.length > 0 && (
                <div className="rounded-xl border border-[#263449] bg-[#0A101B] p-3 space-y-1.5">
                  {currentSlide.citations.map((c, idx) => (
                    <div
                      key={`${c.source_id || idx}`}
                      className="flex flex-wrap items-baseline gap-2 text-xs text-[#CBD5E1]"
                    >
                      <span className="rounded border border-[#3B82F6]/40 bg-[#3B82F6]/15 px-1.5 py-0.2 font-mono text-[10.5px] font-semibold text-[#93C5FD]">
                        {c.source_id}
                      </span>
                      <span className="font-medium text-[#E2E8F0]">
                        {displayFileName(c.filename)}
                      </span>
                      {c.page != null && (
                        <span className="text-[11px] text-[#94A3B8]">Page {c.page}</span>
                      )}
                      {c.text && (
                        <span className="text-[11px] text-[#94A3B8]">— {c.text}</span>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      ) : (
        /* Grid Overview of All Slides */
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {slides.map((s, idx) => {
            const layout = (s.layout_type || 'bullet_points').toLowerCase()
            const previewBullets = (s.bullets || []).slice(0, 3)
            const thumbUrl = resolveSlideImageUrl(presentation, s)
            return (
              <button
                key={s.slide_number || idx}
                type="button"
                onClick={() => {
                  setActiveIdx(idx)
                  setViewMode('slide')
                }}
                className={`group rounded-xl border p-3.5 text-left transition duration-150 cursor-pointer ${
                  idx === safeIdx
                    ? 'border-[#3B82F6] bg-[#131D31]'
                    : 'border-[#263449] bg-[#0D1422] hover:border-[#3B82F6]/55 hover:bg-[#131D31]'
                }`}
              >
                <div className="flex items-center justify-between gap-2 text-[10.5px] text-[#94A3B8]">
                  <span className="font-mono font-semibold text-[#93C5FD]">
                    Slide {s.slide_number}
                  </span>
                  <span className="rounded border border-[#263449] bg-[#1B2432]/70 px-1.5 py-0.2 text-[10px]">
                    {LAYOUT_LABELS[layout] || layout.replace(/_/g, ' ')}
                  </span>
                </div>
                {thumbUrl && (
                  <div className="mt-2 overflow-hidden rounded-lg border border-[#263449]/80 bg-[#080D16]">
                    <img
                      src={thumbUrl}
                      alt={s.image?.alt_text || s.title || ''}
                      className="h-24 w-full object-cover"
                      loading="lazy"
                    />
                  </div>
                )}
                <p className="mt-1.5 truncate text-[13px] font-semibold text-white group-hover:text-[#93C5FD]">
                  {s.title}
                </p>
                {s.subtitle && (
                  <p className="mt-0.5 truncate text-[11px] text-[#94A3B8]">{s.subtitle}</p>
                )}
                {s.stats?.length > 0 && (
                  <p className={`mt-1.5 text-xs font-semibold ${themeStyle.accentText}`}>
                    {s.stats.map((st) => `${st.value} ${st.label}`).join(' · ')}
                  </p>
                )}
                {s.chart && (
                  <p className="mt-1.5 text-[11px] text-teal-300">
                    Chart: {s.chart.title || `${s.chart.chart_type} chart`}
                  </p>
                )}
                {s.table && (
                  <p className="mt-1.5 text-[11px] text-sky-300">
                    Table: {s.table.title || `${s.table.columns?.length || 0} columns`}
                  </p>
                )}
                {previewBullets.length > 0 && (
                  <ul className="mt-1.5 space-y-0.5 text-[11px] text-[#94A3B8]">
                    {previewBullets.map((b, bIdx) => (
                      <li key={bIdx} className="truncate">
                        • {typeof b === 'string' ? b : b?.text}
                      </li>
                    ))}
                  </ul>
                )}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
