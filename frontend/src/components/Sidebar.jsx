import { useEffect, useRef, useState } from 'react'
import { btnPrimary, inputCls } from '../ui.js'

const rowCls = (active) =>
  `group relative flex items-center rounded-lg border-l-2 transition-all duration-150 ${
    active
      ? 'border-[#3B82F6] bg-[#3B82F6]/12 text-white font-medium shadow-xs'
      : 'border-transparent text-[#E2E8F0]/90 hover:bg-[#1B2432]/80 hover:text-white'
  }`

function NotebookIcon({ active }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      className={`h-4 w-4 shrink-0 transition-colors duration-150 ${
        active ? 'text-[#3B82F6]' : 'text-[#94A3B8] group-hover:text-[#E2E8F0]'
      }`}
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M5.75 3.25h8.5A1.75 1.75 0 0 1 16 5v10a1.75 1.75 0 0 1-1.75 1.75h-8.5A1.75 1.75 0 0 1 4 15V5a1.75 1.75 0 0 1 1.75-1.75Z"
      />
      <path strokeLinecap="round" strokeLinejoin="round" d="M7.25 3.5v13M9.75 7.5h3.25M9.75 10.5h2.25" />
    </svg>
  )
}

function ChatBubbleIcon({ active }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      className={`h-4 w-4 shrink-0 transition-colors duration-150 ${
        active ? 'text-[#3B82F6]' : 'text-[#94A3B8] group-hover:text-[#E2E8F0]'
      }`}
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M4.25 5.5A1.75 1.75 0 0 1 6 3.75h8A1.75 1.75 0 0 1 15.75 5.5v6A1.75 1.75 0 0 1 14 13.25H8.5l-3.25 2.5v-2.5H6a1.75 1.75 0 0 1-1.75-1.75v-6Z"
      />
    </svg>
  )
}

function SectionChevron({ open }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className={`h-3.5 w-3.5 shrink-0 text-[#94A3B8] transition-transform duration-150 ${
        open ? 'rotate-90' : ''
      }`}
    >
      <path strokeLinecap="round" strokeLinejoin="round" d="M6 3.75 10.25 8 6 12.25" />
    </svg>
  )
}

function RowActionsMenu({ label, open, menuRef, onToggle, onRename, onDelete }) {
  return (
    <div ref={open ? menuRef : null} className="relative pr-1.5 shrink-0">
      <button
        type="button"
        aria-label={`Options for ${label}`}
        aria-expanded={open}
        title="Options"
        onClick={(e) => {
          e.stopPropagation()
          onToggle()
        }}
        className={`flex h-6.5 w-6.5 items-center justify-center rounded-md text-[#94A3B8] hover:bg-[#263449] hover:text-white transition duration-150 cursor-pointer ${
          open ? 'opacity-100 bg-[#263449] text-white' : 'opacity-0 group-hover:opacity-100 focus:opacity-100'
        }`}
      >
        <svg aria-hidden="true" viewBox="0 0 16 16" fill="currentColor" className="h-3.5 w-3.5">
          <circle cx="3" cy="8" r="1.35" />
          <circle cx="8" cy="8" r="1.35" />
          <circle cx="13" cy="8" r="1.35" />
        </svg>
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-1.5 top-full mt-1 z-40 w-34 overflow-hidden rounded-xl border border-[#263449] bg-[#1B2432] py-1 text-xs shadow-xl shadow-black/70"
        >
          <button
            type="button"
            role="menuitem"
            onClick={(e) => {
              e.stopPropagation()
              onRename()
            }}
            className="flex w-full items-center gap-2 px-3 py-1.5 text-left font-medium text-[#E2E8F0] hover:bg-[#263449] hover:text-white transition duration-150 cursor-pointer"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              className="h-3.5 w-3.5 text-[#94A3B8]"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M11.25 2.75 13.25 4.75M3 13l.65-2.6L11 3.05a1.41 1.41 0 0 1 2 2L5.65 12.4 3 13Z"
              />
            </svg>
            <span>Rename</span>
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={(e) => {
              e.stopPropagation()
              onDelete()
            }}
            className="flex w-full items-center gap-2 px-3 py-1.5 text-left font-medium text-red-400 hover:bg-red-950/50 hover:text-red-300 transition duration-150 cursor-pointer"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              className="h-3.5 w-3.5"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M3.25 4.5h9.5M6.25 4.5V3.25h3.5V4.5m-5 0 .5 8.25h5.5l.5-8.25"
              />
            </svg>
            <span>Delete</span>
          </button>
        </div>
      )}
    </div>
  )
}

export default function Sidebar({
  health,
  notebooks,
  activeId,
  loading,
  user,
  onCheckHealth,
  onSelect,
  onCreate,
  onRename,
  onDelete,
  conversations,
  activeConvId,
  convLoading,
  onNewChat,
  onSelectConv,
  onRenameConv,
  onDeleteConv,
  onLogout,
  mobileOpen = false,
  onCloseMobile,
}) {
  const [title, setTitle] = useState('')
  const [creating, setCreating] = useState(false)
  const [openMenuKey, setOpenMenuKey] = useState(null)
  const [notebooksOpen, setNotebooksOpen] = useState(true)
  const [chatsOpen, setChatsOpen] = useState(true)
  const menuContainerRef = useRef(null)

  useEffect(() => {
    if (openMenuKey == null) return
    const handleOutside = (e) => {
      if (menuContainerRef.current && !menuContainerRef.current.contains(e.target)) {
        setOpenMenuKey(null)
      }
    }
    const handleKey = (e) => {
      if (e.key === 'Escape') setOpenMenuKey(null)
    }
    document.addEventListener('mousedown', handleOutside)
    document.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('mousedown', handleOutside)
      document.removeEventListener('keydown', handleKey)
    }
  }, [openMenuKey])

  const submit = async (e) => {
    e.preventDefault()
    if (!title.trim() || creating) return
    setCreating(true)
    const ok = await onCreate(title.trim())
    setCreating(false)
    if (ok) setTitle('')
  }

  const dot =
    health === 'online'
      ? 'bg-emerald-400'
      : health === 'offline'
        ? 'bg-red-500'
        : 'bg-amber-400 animate-pulse'

  const healthPillCls =
    health === 'online'
      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
      : health === 'offline'
        ? 'border-red-500/30 bg-red-500/10 text-red-300'
        : 'border-amber-500/30 bg-amber-500/10 text-amber-300'

  const userInitial = (user?.email || 'U').trim().charAt(0).toUpperCase()

  return (
    <aside
      aria-label="Notebooks and Chats"
      className={`fixed inset-y-0 left-0 z-40 h-full w-64 shrink-0 border-r border-[#263449]/80 bg-[#111827] flex flex-col overflow-hidden transition-transform duration-200 ease-out md:static md:z-auto md:translate-x-0 ${
        mobileOpen ? 'translate-x-0 shadow-2xl shadow-black/80' : '-translate-x-full'
      }`}
    >
      {/* Pinned Top Brand Header */}
      <div className="shrink-0 px-3.5 py-3.5 border-b border-[#263449]/75 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[#3B82F6]/35 bg-[#3B82F6]/15 text-[#3B82F6]">
            <svg
              aria-hidden="true"
              viewBox="0 0 20 20"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.75"
              className="h-4 w-4"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M5.5 3h8.25A1.75 1.75 0 0 1 15.5 4.75v10.5A1.75 1.75 0 0 1 13.75 17H5.5A1.5 1.5 0 0 1 4 15.5v-11A1.5 1.5 0 0 1 5.5 3Z"
              />
              <path strokeLinecap="round" strokeLinejoin="round" d="M7.25 7h5.25M7.25 10h3.5" />
            </svg>
          </div>
          <div className="min-w-0">
            <h1 className="font-semibold text-[13px] text-[#E2E8F0] truncate leading-tight">
              Local Smart Notebook
            </h1>
            <p className="text-[10px] text-[#94A3B8] truncate leading-tight">Local AI Workspace</p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={onCheckHealth}
            title="Check backend status (GET /)"
            className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-medium transition duration-150 hover:brightness-110 cursor-pointer ${healthPillCls}`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
            <span>{health === 'online' ? 'Online' : health === 'offline' ? 'Offline' : '…'}</span>
          </button>

          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close sidebar"
              className="md:hidden flex h-7 w-7 items-center justify-center rounded-lg text-[#94A3B8] hover:bg-[#1B2432] hover:text-white cursor-pointer"
            >
              <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-4 w-4">
                <path strokeLinecap="round" strokeLinejoin="round" d="M4 4l8 8M12 4l-8 8" />
              </svg>
            </button>
          )}
        </div>
      </div>

      {/* Independently Scrollable Notebooks + Chats Navigation */}
      <div className="custom-scroll flex-1 min-h-0 overflow-y-auto">
        <form onSubmit={submit} className="p-3 flex gap-1.5">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="New notebook…"
            className={`${inputCls} min-w-0 flex-1 py-1.5 text-xs`}
          />
          <button
            type="submit"
            disabled={!title.trim() || creating}
            className={`${btnPrimary} px-3 py-1.5 text-xs`}
          >
            Add
          </button>
        </form>

        {/* Collapsible Notebooks Section */}
        <nav aria-label="Notebooks" className="px-2.5 pb-2.5">
          <button
            type="button"
            onClick={() => setNotebooksOpen((v) => !v)}
            aria-expanded={notebooksOpen}
            className="flex w-full items-center justify-between rounded-md px-1.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8] hover:bg-[#1B2432]/60 hover:text-[#E2E8F0] transition duration-150 cursor-pointer"
          >
            <span className="flex items-center gap-1.5">
              <SectionChevron open={notebooksOpen} />
              <span>Notebooks</span>
            </span>
            <span className="rounded-full bg-[#1B2432] px-1.5 py-0.2 text-[10px] font-medium text-[#94A3B8]">
              {notebooks.length}
            </span>
          </button>

          {notebooksOpen && (
            <div className="mt-1">
              {loading && <p className="px-2.5 py-2 text-xs text-[#94A3B8]">Loading…</p>}
              {!loading && notebooks.length === 0 && (
                <p className="px-2.5 py-2 text-xs text-[#94A3B8]">
                  No notebooks yet. Create one above.
                </p>
              )}
              <ul className="space-y-0.5">
                {notebooks.map((n) => {
                  const key = `nb-${n.id}`
                  const active = n.id === activeId
                  return (
                    <li key={n.id} className={rowCls(active)}>
                      <button
                        type="button"
                        title={n.title}
                        onClick={() => {
                          onSelect(n.id)
                          onCloseMobile?.()
                        }}
                        className="flex flex-1 min-w-0 items-center gap-2 text-left px-2.5 py-1.5 text-[13px] cursor-pointer"
                      >
                        <NotebookIcon active={active} />
                        <span className="truncate">{n.title}</span>
                      </button>
                      <RowActionsMenu
                        label={n.title}
                        open={openMenuKey === key}
                        menuRef={menuContainerRef}
                        onToggle={() => setOpenMenuKey((cur) => (cur === key ? null : key))}
                        onRename={() => {
                          setOpenMenuKey(null)
                          onRename(n)
                        }}
                        onDelete={() => {
                          setOpenMenuKey(null)
                          onDelete(n)
                        }}
                      />
                    </li>
                  )
                })}
              </ul>
            </div>
          )}
        </nav>

        {/* Collapsible Chats Section */}
        {activeId != null && (
          <nav aria-label="Chats" className="px-2.5 pb-4 border-t border-[#263449]/70 pt-2.5">
            <div className="flex items-center justify-between gap-1">
              <button
                type="button"
                onClick={() => setChatsOpen((v) => !v)}
                aria-expanded={chatsOpen}
                className="flex flex-1 min-w-0 items-center gap-1.5 rounded-md px-1.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8] hover:bg-[#1B2432]/60 hover:text-[#E2E8F0] transition duration-150 cursor-pointer"
              >
                <SectionChevron open={chatsOpen} />
                <span>Chats</span>
                <span className="rounded-full bg-[#1B2432] px-1.5 text-[10px] font-medium text-[#94A3B8]">
                  {conversations.length}
                </span>
              </button>

              <button
                type="button"
                onClick={() => {
                  setChatsOpen(true)
                  onNewChat()
                  onCloseMobile?.()
                }}
                className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#3B82F6]/35 bg-[#3B82F6]/12 px-2 py-0.5 text-[11px] font-medium text-[#60A5FA] hover:border-[#3B82F6] hover:bg-[#3B82F6]/20 hover:text-white transition duration-150 cursor-pointer"
              >
                <span>+</span>
                <span>New chat</span>
              </button>
            </div>

            {chatsOpen && (
              <div className="mt-1.5">
                {convLoading && <p className="px-2.5 py-2 text-xs text-[#94A3B8]">Loading…</p>}
                {!convLoading && conversations.length === 0 && (
                  <p className="px-2.5 py-2 text-xs text-[#94A3B8]">No chats in this notebook yet.</p>
                )}
                <ul className="space-y-0.5 pb-14">
                  {conversations.map((c) => {
                    const key = `chat-${c.id}`
                    const active = c.id === activeConvId
                    return (
                      <li key={c.id} className={rowCls(active)}>
                        <button
                          type="button"
                          title={c.title}
                          onClick={() => {
                            onSelectConv(c.id)
                            onCloseMobile?.()
                          }}
                          className="flex flex-1 min-w-0 items-center gap-2 text-left px-2.5 py-1.5 text-[13px] cursor-pointer"
                        >
                          <ChatBubbleIcon active={active} />
                          <span className="truncate">{c.title}</span>
                        </button>
                        <RowActionsMenu
                          label={c.title}
                          open={openMenuKey === key}
                          menuRef={menuContainerRef}
                          onToggle={() => setOpenMenuKey((cur) => (cur === key ? null : key))}
                          onRename={() => {
                            setOpenMenuKey(null)
                            onRenameConv(c)
                          }}
                          onDelete={() => {
                            setOpenMenuKey(null)
                            onDeleteConv(c)
                          }}
                        />
                      </li>
                    )
                  })}
                </ul>
              </div>
            )}
          </nav>
        )}
      </div>

      {/* Pinned Bottom User Profile Footer */}
      <div className="shrink-0 border-t border-[#263449]/75 bg-[#0E1420] px-3 py-2.5 text-xs flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[#263449] bg-[#1B2432] text-[11px] font-semibold text-[#E2E8F0]">
            {userInitial}
          </span>
          <span className="truncate text-[#94A3B8]" title={user?.email}>
            {user?.email}
          </span>
        </div>
        <button
          type="button"
          onClick={onLogout}
          title="Sign out"
          className="inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-[#E2E8F0] hover:bg-[#1B2432] hover:text-[#3B82F6] transition duration-150 cursor-pointer"
        >
          <span>Sign out</span>
        </button>
      </div>
    </aside>
  )
}
