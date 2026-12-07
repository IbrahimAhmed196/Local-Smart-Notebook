import { useEffect, useRef, useState } from 'react'
import { btnPrimary, inputCls } from '../ui.js'

const rowCls = (active) =>
  `group flex items-center rounded-lg transition-colors ${
    active
      ? 'bg-[#2563EB]/15 border-l-2 border-[#3B82F6] text-white font-medium'
      : 'text-[#F4F4F5] hover:bg-[#161922] border-l-2 border-transparent'
  }`

function RowActionsMenu({ label, open, menuRef, onToggle, onRename, onDelete }) {
  return (
    <div ref={open ? menuRef : null} className="relative pr-1.5">
      <button
        type="button"
        aria-label={`Options for ${label}`}
        aria-expanded={open}
        title="Options"
        onClick={(e) => {
          e.stopPropagation()
          onToggle()
        }}
        className={`flex h-7 w-7 items-center justify-center rounded-md text-[#9CA3AF] hover:bg-[#1F2430] hover:text-white transition cursor-pointer ${
          open ? 'opacity-100 bg-[#1F2430] text-white' : 'opacity-70 group-hover:opacity-100'
        }`}
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 16 16"
          fill="currentColor"
          className="h-4 w-4"
        >
          <circle cx="3" cy="8" r="1.4" />
          <circle cx="8" cy="8" r="1.4" />
          <circle cx="13" cy="8" r="1.4" />
        </svg>
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-1.5 top-full mt-1 z-30 w-32 overflow-hidden rounded-xl border border-[#262B38] bg-[#14171F] py-1 text-xs shadow-xl shadow-black/80"
        >
          <button
            type="button"
            role="menuitem"
            onClick={(e) => {
              e.stopPropagation()
              onRename()
            }}
            className="flex w-full items-center gap-2 px-3 py-2 text-left font-medium text-[#F4F4F5] hover:bg-[#2563EB]/20 hover:text-white cursor-pointer"
          >
            <span>Rename</span>
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={(e) => {
              e.stopPropagation()
              onDelete()
            }}
            className="flex w-full items-center gap-2 px-3 py-2 text-left font-medium text-red-400 hover:bg-red-950/50 hover:text-red-300 cursor-pointer"
          >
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
}) {
  const [title, setTitle] = useState('')
  const [creating, setCreating] = useState(false)
  const [openMenuKey, setOpenMenuKey] = useState(null)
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

  return (
    <aside className="h-full w-64 shrink-0 bg-[#111318] border-r border-[#1F2430] flex flex-col overflow-hidden">
      {/* Pinned Top Brand Header */}
      <div className="shrink-0 px-4 py-3.5 border-b border-[#1F2430] flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full bg-[#3B82F6]" />
          <h1 className="font-semibold text-sm text-white truncate">Local Smart Notebook</h1>
        </div>
        <button
          onClick={onCheckHealth}
          title="Check backend (GET /)"
          className="flex shrink-0 items-center gap-1.5 text-xs text-[#9CA3AF] hover:text-white cursor-pointer"
        >
          <span className={`h-2 w-2 rounded-full ${dot}`} />
          {health === 'online' ? 'online' : health === 'offline' ? 'offline' : '…'}
        </button>
      </div>

      {/* Independently Scrollable Notebooks + Chats List */}
      <div className="custom-scroll flex-1 min-h-0 overflow-y-auto">
        <form onSubmit={submit} className="p-3 flex gap-2">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="New notebook title"
            className={`${inputCls} min-w-0 flex-1`}
          />
          <button disabled={!title.trim() || creating} className={btnPrimary}>
            Add
          </button>
        </form>

        <nav className="px-2 pb-3">
          <p className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider text-[#9CA3AF]">
            Notebooks
          </p>
          {loading && <p className="px-2 py-2 text-sm text-[#9CA3AF]">Loading…</p>}
          {!loading && notebooks.length === 0 && (
            <p className="px-2 py-2 text-xs text-[#9CA3AF]">No notebooks yet. Create one above.</p>
          )}
          <ul className="space-y-0.5 mt-1">
            {notebooks.map((n) => {
              const key = `nb-${n.id}`
              return (
                <li key={n.id} className={`relative ${rowCls(n.id === activeId)}`}>
                  <button
                    type="button"
                    onClick={() => onSelect(n.id)}
                    className="flex-1 min-w-0 text-left px-3 py-2 text-sm truncate cursor-pointer"
                  >
                    {n.title}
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
        </nav>

        {activeId != null && (
          <nav className="px-2 pb-3 border-t border-[#1F2430] pt-3">
            <div className="flex items-center justify-between px-2 py-1">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#9CA3AF]">
                Chats
              </p>
              <button
                onClick={onNewChat}
                className="text-xs font-medium text-[#3B82F6] hover:text-white transition cursor-pointer"
              >
                + New chat
              </button>
            </div>
            {convLoading && <p className="px-2 py-2 text-sm text-[#9CA3AF]">Loading…</p>}
            {!convLoading && conversations.length === 0 && (
              <p className="px-2 py-2 text-xs text-[#9CA3AF]">No chats in this notebook.</p>
            )}
            <ul className="space-y-0.5 mt-1 pb-16">
              {conversations.map((c) => {
                const key = `chat-${c.id}`
                return (
                  <li key={c.id} className={`relative ${rowCls(c.id === activeConvId)}`}>
                    <button
                      type="button"
                      onClick={() => onSelectConv(c.id)}
                      className="flex-1 min-w-0 text-left px-3 py-2 text-sm truncate cursor-pointer"
                    >
                      {c.title}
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
          </nav>
        )}
      </div>

      {/* Pinned Bottom User Profile Footer */}
      <div className="shrink-0 border-t border-[#1F2430] bg-[#14171F] p-3 text-xs flex items-center justify-between gap-2">
        <span className="truncate text-[#9CA3AF]" title={user?.email}>
          {user?.email}
        </span>
        <button
          onClick={onLogout}
          className="text-[#F4F4F5] hover:text-[#3B82F6] font-medium shrink-0 transition cursor-pointer"
        >
          Sign out
        </button>
      </div>
    </aside>
  )
}
