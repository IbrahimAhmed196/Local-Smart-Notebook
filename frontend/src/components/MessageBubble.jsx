// One stored message. Assistant messages grounded in RAG include `citations`:
// the exact chunks/excerpts from the uploaded file(s) used to generate the answer.
import { useState } from 'react'
import { getBaseUrl } from '../services/api.js'

function CitationCard({ citation }) {
  const [expanded, setExpanded] = useState(false)
  const text = (citation.text || '').trim()
  const isLong = text.length > 320
  const shown = expanded || !isLong ? text : `${text.slice(0, 320).trimEnd()}…`

  return (
    <div className="rounded-xl border border-mauve-700/80 bg-black/70 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5 font-medium text-mauve-100">
          <span className="inline-flex h-5 min-w-5 items-center justify-center rounded bg-mauve-700 px-1.5 text-[11px] font-bold text-white">
            [{citation.n}]
          </span>
          <span className="text-white">{citation.filename}</span>
          {citation.document_id != null && (
            <span className="text-mauve-300">· File #{citation.document_id}</span>
          )}
          {citation.page != null && (
            <span className="rounded bg-mauve-900 px-1.5 py-0.5 text-[11px] text-mauve-200">
              p. {citation.page}
            </span>
          )}
          {citation.section && (
            <span className="text-mauve-300">· {citation.section}</span>
          )}
        </div>
        {typeof citation.score === 'number' && (
          <span className="shrink-0 rounded-full border border-mauve-700 px-2 py-0.5 text-[11px] text-mauve-200">
            {Math.round(citation.score * 100)}% match
          </span>
        )}
      </div>

      {text && (
        <blockquote className="mt-2 border-l-2 border-mauve-500 pl-2.5 whitespace-pre-wrap break-words text-mauve-100 leading-relaxed">
          {shown}
        </blockquote>
      )}

      {isLong && (
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="mt-1.5 text-[11px] font-medium text-mauve-300 hover:text-white"
        >
          {expanded ? 'Show less' : 'Show full excerpt'}
        </button>
      )}
    </div>
  )
}

export default function MessageBubble({ message }) {
  const mine = message.sender === 'user'

  const rawImageUrl =
    message.image_url ||
    message.imageUrl ||
    null

  const imageUrl =
    rawImageUrl && rawImageUrl.startsWith('/') && !rawImageUrl.startsWith('//')
      ? `${getBaseUrl()}${rawImageUrl}`
      : rawImageUrl

  const featureNames = {
    infographic: 'Infographic',
    presentation: 'Presentation',
    analysis: 'Analysis',
    chat: 'Normal Chat',
  }

  const featureName = message.feature
    ? featureNames[message.feature] || message.feature
    : null

  const citations = Array.isArray(message.citations) ? message.citations : []

  return (
    <div className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${
          mine
            ? 'bg-mauve-600 text-white rounded-br-sm'
            : 'bg-mauve-950 border border-mauve-800 text-white rounded-bl-sm'
        }`}
      >
        {featureName && (
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-mauve-200">
            <span aria-hidden="true">✧</span>
            <span>{featureName}</span>
          </div>
        )}

        <p className="whitespace-pre-wrap break-words">
          {message.content}
        </p>

        {!mine && citations.length > 0 && (
          <div className="mt-3 space-y-2 border-t border-mauve-800 pt-2.5">
            <p className="text-xs font-semibold text-mauve-200">
              Source excerpt{citations.length === 1 ? '' : 's'} from file ({citations.length}):
            </p>
            <div className="space-y-2">
              {citations.map((c) => (
                <CitationCard key={`${c.n}-${c.chunk_id || c.filename}`} citation={c} />
              ))}
            </div>
          </div>
        )}

        {imageUrl && (
          <div className="mt-3 space-y-2">
            <a
              href={imageUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="block"
            >
              <img
                src={imageUrl}
                alt="Infographic attachment"
                loading="lazy"
                className="max-h-[420px] max-w-full rounded-xl
                  border border-mauve-700 object-contain"
              />
            </a>

            <a
              href={imageUrl}
              download="infographic.png"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 rounded-lg
                border border-mauve-400/40 px-3 py-2 text-xs
                font-medium text-white transition hover:bg-mauve-800"
            >
              ↓ Download image
            </a>
          </div>
        )}
        <p className="mt-1 text-[11px] text-mauve-200">
          #{message.id} ·{' '}
          {new Date(message.timestamp).toLocaleTimeString()}
        </p>
      </div>
    </div>
  )
}
