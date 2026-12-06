import { useEffect, useRef, useState } from 'react'
import ChatInput from './ChatInput.jsx'
import MessageBubble from './MessageBubble.jsx'
import { btnGhost, errorBox } from '../ui.js'

export default function ChatWindow({
  notebook,
  conversation,
  messages,
  loading,
  error,
  sending,
  onSend,
  onRefresh,
  onUpload,
  uploading,
  uploadStatus,
  accept,
  docs,
  selectedFileIds,
  onChangeSelectedIds,
  onDownloadPresentation,
}) {
  const scrollBoxRef = useRef(null)
  const dragDepth = useRef(0)
  const [dragging, setDragging] = useState(false)
  const [showScrollBottom, setShowScrollBottom] = useState(false)
  const prevMsgCountRef = useRef(0)
  const prevConvIdRef = useRef(null)

  // Auto-scroll ONLY the internal chat scroll container when switching chats or adding a message
  useEffect(() => {
    const el = scrollBoxRef.current
    if (!el) return
    const convChanged = prevConvIdRef.current !== (conversation?.id ?? null)
    const msgAdded = messages.length > prevMsgCountRef.current
    prevConvIdRef.current = conversation?.id ?? null
    prevMsgCountRef.current = messages.length

    if (convChanged || msgAdded) {
      el.scrollTo({
        top: el.scrollHeight,
        behavior: convChanged ? 'auto' : 'smooth',
      })
    }
  }, [messages.length, conversation?.id])

  const handleScroll = () => {
    const el = scrollBoxRef.current
    if (!el) return
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowScrollBottom(distFromBottom > 160)
  }

  const scrollToBottom = () => {
    scrollBoxRef.current?.scrollTo({
      top: scrollBoxRef.current.scrollHeight,
      behavior: 'smooth',
    })
  }

  const scrollToTop = () => {
    scrollBoxRef.current?.scrollTo({
      top: 0,
      behavior: 'smooth',
    })
  }

  const handleDragEnter = (e) => {
    e.preventDefault()
    e.stopPropagation()
    if (!notebook || uploading) return
    dragDepth.current += 1
    if (e.dataTransfer?.types?.includes('Files')) {
      setDragging(true)
    }
  }

  const handleDragLeave = (e) => {
    e.preventDefault()
    e.stopPropagation()
    dragDepth.current = Math.max(0, dragDepth.current - 1)
    if (dragDepth.current === 0) setDragging(false)
  }

  const handleDragOver = (e) => {
    e.preventDefault()
    e.stopPropagation()
  }

  const handleDrop = (e) => {
    e.preventDefault()
    e.stopPropagation()
    dragDepth.current = 0
    setDragging(false)
    if (!notebook || uploading) return
    const dropped = Array.from(e.dataTransfer?.files || [])
    if (dropped.length > 0) {
      onUpload?.(dropped)
    }
  }

  return (
    <section
      onDragEnter={handleDragEnter}
      onDragLeave={handleDragLeave}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
      className="relative flex-1 min-h-0 min-w-0 flex flex-col overflow-hidden rounded-2xl border border-[#1F2430] bg-[#0B0D12] shadow-2xl shadow-black/70"
    >
      {/* Drag & Drop Auto-Upload Overlay */}
      {dragging && notebook && (
        <div className="pointer-events-none absolute inset-3 z-40 flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[#3B82F6] bg-[#09090B]/90 backdrop-blur-sm">
          <div className="rounded-xl border border-[#262B38] bg-[#161922] px-6 py-4 text-center shadow-2xl">
            <p className="text-base font-semibold text-white">Drop files to upload &amp; index</p>
            <p className="mt-1 text-xs text-[#9CA3AF]">
              .pdf / .docx / .txt indexed into ChromaDB · .xlsx / .csv saved directly in SQLite DB
            </p>
          </div>
        </div>
      )}

      {/* Pinned Top Bar of the Separated Chat Window */}
      <div className="shrink-0 flex items-center justify-between gap-3 border-b border-[#1F2430] bg-[#111318] px-5 py-3">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-white truncate">
            {conversation
              ? conversation.title
              : notebook
                ? notebook.title
                : 'No notebook selected'}
          </h2>
          <p className="text-[11px] text-[#9CA3AF] truncate">
            {conversation
              ? `Chat #${conversation.id} · ${messages.length} message${messages.length === 1 ? '' : 's'}`
              : notebook
                ? `Active notebook: ${notebook.title}`
                : 'Select or create a notebook on the left'}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          {messages.length > 2 && (
            <button
              type="button"
              onClick={scrollToTop}
              title="Scroll to top of chat"
              className={`${btnGhost} py-1 px-2.5 text-xs`}
            >
              ↑ Top
            </button>
          )}
          {conversation && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className={`${btnGhost} py-1 px-2.5 text-xs`}
            >
              {loading ? 'Loading…' : 'Reload'}
            </button>
          )}
        </div>
      </div>

      {/* Independently Scrollable Message Viewport */}
      <div
        ref={scrollBoxRef}
        onScroll={handleScroll}
        className="custom-scroll relative flex-1 min-h-0 overflow-y-auto overscroll-contain px-5 py-5"
      >
        <div className="mx-auto max-w-3xl space-y-3.5 pb-2">
          {!notebook && (
            <p className="text-sm text-[#9CA3AF] text-center py-10">
              Select or create a notebook in the left sidebar to begin.
            </p>
          )}

          {error && <p className={errorBox}>✕ {error}</p>}

          {notebook && !conversation && (
            <div className="rounded-2xl border border-dashed border-[#262B38] bg-[#111318]/70 px-6 py-8 text-center">
              <p className="text-sm font-medium text-white">
                Upload sources &amp; choose a mode below
              </p>
              <p className="mt-1 text-xs text-[#9CA3AF]">
                Drag &amp; drop files here or click <strong className="text-white">+ Upload Source</strong> on the right — documents (.pdf, .docx, .txt) are indexed into ChromaDB for RAG, while spreadsheets (.xlsx, .csv) are saved directly in the database for Data Analysis.
              </p>
            </div>
          )}

          {conversation && messages.length === 0 && !loading && (
            <p className="text-sm text-[#9CA3AF] text-center py-8">No messages yet.</p>
          )}

          {messages.map((m) => (
            <MessageBubble
              key={m.id}
              message={m}
              onDownloadPresentation={onDownloadPresentation}
            />
          ))}
        </div>
      </div>

      {/* Floating "Jump to Latest" pill when scrolled up */}
      {showScrollBottom && (
        <button
          type="button"
          onClick={scrollToBottom}
          className="absolute right-6 bottom-36 z-20 inline-flex items-center gap-1.5 rounded-full border border-[#3B82F6] bg-[#14171F]/95 px-3 py-1.5 text-xs font-semibold text-white shadow-lg shadow-black/60 hover:bg-[#2563EB] transition cursor-pointer"
        >
          <span>↓ Latest</span>
        </button>
      )}

      {/* Pinned Bottom Smart Prompt Box */}
      <div className="shrink-0 border-t border-[#1F2430] bg-[#111318]/80 px-4 py-3">
        <div className="mx-auto max-w-3xl">
          <ChatInput
            disabled={!notebook}
            sending={sending}
            onSend={onSend}
            onUpload={onUpload}
            uploading={uploading}
            uploadStatus={uploadStatus}
            accept={accept}
            docs={docs}
            selectedFileIds={selectedFileIds}
            onChangeSelectedIds={onChangeSelectedIds}
          />
        </div>
      </div>
    </section>
  )
}
