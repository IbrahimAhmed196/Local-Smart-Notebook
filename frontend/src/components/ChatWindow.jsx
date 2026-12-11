import { useEffect, useRef, useState } from 'react'
import ChatInput from './ChatInput.jsx'
import MessageBubble from './MessageBubble.jsx'
import { btnGhost } from '../ui.js'

export default function ChatWindow({
  notebook,
  conversation,
  messages,
  loading,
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
  rightSidebarOpen = true,
  mobileRightOpen = false,
  onToggleRightSidebar,
  onOpenMobileLeft,
  onOpenMobileRight,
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

  const fileCount = docs?.length || 0
  const baseRailCls = rightSidebarOpen
    ? 'max-w-[920px] xl:max-w-[960px]'
    : 'max-w-[980px] xl:max-w-[1040px]'

  return (
    <section
      onDragEnter={handleDragEnter}
      onDragLeave={handleDragLeave}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
      className="relative flex-1 min-h-0 min-w-0 flex flex-col overflow-hidden rounded-2xl border border-[#263449]/85 bg-[#090D14] shadow-xl shadow-black/50"
    >
      {/* Drag & Drop Auto-Upload Overlay */}
      {dragging && notebook && (
        <div className="pointer-events-none absolute inset-3 z-40 flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[#3B82F6] bg-[#090D14]/92 backdrop-blur-sm">
          <div className="rounded-2xl border border-[#263449] bg-[#1B2432] px-6 py-5 text-center shadow-2xl">
            <p className="text-base font-semibold text-[#E2E8F0]">Drop files to attach to this chat</p>
            <p className="mt-1 text-xs text-[#94A3B8]">
              .pdf / .docx / .txt indexed into ChromaDB · .xlsx / .csv saved directly in SQLite DB
            </p>
          </div>
        </div>
      )}

      {/* Pinned Chat Header */}
      <header className="shrink-0 flex items-center justify-between gap-3 border-b border-[#263449]/75 bg-[#111827]/90 px-4 sm:px-5 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          {onOpenMobileLeft && (
            <button
              type="button"
              onClick={onOpenMobileLeft}
              aria-label="Open notebooks and chats sidebar"
              title="Notebooks & Chats"
              className="md:hidden flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#263449] bg-[#1B2432] text-[#E2E8F0] hover:border-[#3B82F6] cursor-pointer"
            >
              <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-4 w-4">
                <path strokeLinecap="round" d="M3 5h12M3 9h12M3 13h12" />
              </svg>
            </button>
          )}

          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold text-[#E2E8F0] truncate leading-snug">
              {conversation
                ? conversation.title
                : notebook
                  ? notebook.title
                  : 'No notebook selected'}
            </h2>
            <p className="text-[11px] text-[#94A3B8] truncate leading-tight">
              {conversation && notebook
                ? notebook.title
                : notebook
                  ? `New chat in ${notebook.title}`
                  : 'Select or create a notebook on the left'}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          {messages.length > 2 && (
            <button
              type="button"
              onClick={scrollToTop}
              title="Scroll to top of chat"
              className={`${btnGhost} py-1 px-2.5 text-xs`}
            >
              <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-3.5 w-3.5 text-[#94A3B8]">
                <path strokeLinecap="round" strokeLinejoin="round" d="M8 12.75V3.5m0 0L4.5 7M8 3.5 11.5 7" />
              </svg>
              <span>Top</span>
            </button>
          )}

          {conversation && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              title="Reload messages"
              className={`${btnGhost} py-1 px-2.5 text-xs`}
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                className={`h-3.5 w-3.5 text-[#94A3B8] ${loading ? 'animate-spin' : ''}`}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M13.25 8A5.25 5.25 0 1 1 11.7 4.28M13.25 2.75v2.75H10.5"
                />
              </svg>
              <span>{loading ? 'Loading…' : 'Reload'}</span>
            </button>
          )}

          {/* Desktop Right Sidebar Toggle */}
          {onToggleRightSidebar && (
            <button
              type="button"
              onClick={onToggleRightSidebar}
              aria-pressed={rightSidebarOpen}
              title={rightSidebarOpen ? 'Hide Chat Files & Studio' : 'Show Chat Files & Studio'}
              className={`hidden lg:inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition duration-150 cursor-pointer ${
                rightSidebarOpen
                  ? 'border-[#3B82F6]/45 bg-[#3B82F6]/12 text-[#E2E8F0] hover:border-[#3B82F6]'
                  : 'border-[#263449] bg-[#1B2432]/80 text-[#94A3B8] hover:border-[#3B82F6]/60 hover:text-white'
              }`}
            >
              <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                <rect x="2.5" y="3" width="13" height="12" rx="2" />
                <path strokeLinecap="round" d="M11.25 3v12" />
              </svg>
              <span>Files</span>
              {fileCount > 0 && (
                <span className="rounded-full bg-[#263449] px-1.5 text-[10px] font-semibold text-[#E2E8F0]">
                  {fileCount}
                </span>
              )}
            </button>
          )}

          {/* Tablet/Mobile Right Sidebar Drawer Button */}
          {onOpenMobileRight && (
            <button
              type="button"
              onClick={onOpenMobileRight}
              aria-pressed={mobileRightOpen}
              title={mobileRightOpen ? 'Hide Chat Files & Studio' : 'Show Chat Files & Studio'}
              aria-label="Toggle Chat Files and Studio"
              className={`inline-flex lg:hidden items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition duration-150 cursor-pointer ${
                mobileRightOpen
                  ? 'border-[#3B82F6]/45 bg-[#3B82F6]/12 text-[#E2E8F0] hover:border-[#3B82F6]'
                  : 'border-[#263449] bg-[#1B2432]/80 text-[#E2E8F0] hover:border-[#3B82F6]'
              }`}
            >
              <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                <rect x="2.5" y="3" width="13" height="12" rx="2" />
                <path strokeLinecap="round" d="M11.25 3v12" />
              </svg>
              <span>Files</span>
              {fileCount > 0 && (
                <span className="rounded-full bg-[#263449] px-1.5 text-[10px] font-semibold text-[#E2E8F0]">
                  {fileCount}
                </span>
              )}
            </button>
          )}
        </div>
      </header>

      {/* Independently Scrollable Message Stream */}
      <div
        ref={scrollBoxRef}
        onScroll={handleScroll}
        className="custom-scroll chat-scroll-gutter relative flex-1 min-h-0 overflow-y-auto overscroll-contain px-3 sm:px-6 lg:px-8 py-6"
      >
        <div className="w-full space-y-5 pb-3">
          {!notebook && (
            <div className={`mx-auto w-full transition-[max-width] duration-200 ease-out ${baseRailCls}`}>
              <div className="rounded-2xl border border-dashed border-[#263449] bg-[#111827]/60 px-6 py-10 text-center">
                <p className="text-sm font-medium text-[#E2E8F0]">
                  Select or create a notebook in the left sidebar to begin.
                </p>
                <p className="mt-1 text-xs text-[#94A3B8]">
                  Organize your private documents, spreadsheets, and Studio outputs by notebook and chat.
                </p>
              </div>
            </div>
          )}

          {notebook && !conversation && (
            <div className={`mx-auto w-full transition-[max-width] duration-200 ease-out ${baseRailCls}`}>
              <div className="rounded-2xl border border-[#263449] bg-[#111827]/75 px-6 py-8 text-center">
                <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-xl border border-[#3B82F6]/35 bg-[#3B82F6]/12 text-[#3B82F6]">
                  <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-5 w-5">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M4.25 5.5A1.75 1.75 0 0 1 6 3.75h8A1.75 1.75 0 0 1 15.75 5.5v6A1.75 1.75 0 0 1 14 13.25H8.5l-3.25 2.5v-2.5H6a1.75 1.75 0 0 1-1.75-1.75v-6Z" />
                  </svg>
                </div>
                <p className="text-sm font-semibold text-[#E2E8F0]">
                  Start a conversation or attach private sources
                </p>
                <p className="mx-auto mt-1.5 max-w-xl text-xs text-[#94A3B8] leading-relaxed">
                  Drag &amp; drop files here or click <strong className="text-[#E2E8F0]">+</strong> below. Documents (.pdf, .docx, .txt) are indexed into ChromaDB for cited RAG answers, while spreadsheets (.xlsx, .csv) are stored in SQLite for Data Analysis.
                </p>
              </div>
            </div>
          )}

          {conversation && messages.length === 0 && !loading && (
            <p className={`mx-auto w-full ${baseRailCls} text-sm text-[#94A3B8] text-center py-8`}>
              No messages in this chat yet.
            </p>
          )}

          {messages.map((m) => (
            <MessageBubble
              key={m.id}
              message={m}
              rightSidebarOpen={rightSidebarOpen}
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
          className="absolute right-6 bottom-40 z-20 inline-flex items-center gap-1.5 rounded-full border border-[#3B82F6]/60 bg-[#1B2432]/95 px-3 py-1.5 text-xs font-medium text-[#E2E8F0] shadow-lg shadow-black/60 hover:bg-[#3B82F6] hover:text-white transition duration-150 cursor-pointer"
        >
          <span>↓ Latest</span>
        </button>
      )}

      {/* Pinned Bottom Message Composer — aligned with the main conversation rail */}
      <div className="shrink-0 border-t border-[#263449]/75 bg-[#0E1420]/90 px-3 sm:px-6 lg:px-8 py-3">
        <div className={`mx-auto w-full transition-[max-width] duration-200 ease-out ${baseRailCls}`}>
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
