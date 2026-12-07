import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import * as api from './services/api.js'
import { displayFileName } from './ui.js'
import AuthForm from './components/AuthForm.jsx'
import Sidebar from './components/Sidebar.jsx'
import ChatWindow from './components/ChatWindow.jsx'
import SourcesSidebar from './components/SourcesSidebar.jsx'

const DEFAULT_FILTERS = { search: '', sort_by: 'uploaded_at', order: 'desc' }
const SHEET_EXTS = new Set(['csv', 'xlsx', 'xlsm', 'xls'])

const isSpreadsheetDoc = (d) =>
  Boolean(d?.stored_in_db || SHEET_EXTS.has((d?.file_type || '').toLowerCase()))

const isRagUsableDoc = (d) =>
  !isSpreadsheetDoc(d) && (d?.status === 'COMPLETED' || d?.status === 'UPLOADED')

function extractAnalysisFilename(content) {
  const m = /^Analysis of \*\*(.+?)\*\*/.exec(String(content || ''))
  return m ? m[1] : null
}

export default function App() {
  const [authed, setAuthed] = useState(!!api.getToken())
  const [user, setUser] = useState(null)
  const [authBusy, setAuthBusy] = useState(false)
  const [authError, setAuthError] = useState('')
  const [health, setHealth] = useState('checking')

  const [notebooks, setNotebooks] = useState([])
  const [nbLoading, setNbLoading] = useState(false)
  const [activeId, setActiveId] = useState(null)

  const [docs, setDocs] = useState(null)
  const [docsLoading, setDocsLoading] = useState(false)
  const [docsError, setDocsError] = useState('')
  const [types, setTypes] = useState(null)

  // Multi-file selection state synced strictly to the active chat's own files
  const [selectedFileIds, setSelectedFileIds] = useState([])
  const initializedConvRef = useRef(null)

  const [presentations, setPresentations] = useState([])
  const [infographics, setInfographics] = useState([])

  const [conversations, setConversations] = useState([])
  const [convLoading, setConvLoading] = useState(false)
  const [activeConv, setActiveConv] = useState(null)
  const [messages, setMessages] = useState([])
  const [msgLoading, setMsgLoading] = useState(false)
  const [chatError, setChatError] = useState('')
  const [sending, setSending] = useState(false)
  const openSeq = useRef(0)

  const [notice, setNotice] = useState(null)

  const [uploading, setUploading] = useState(false)
  const [uploadingName, setUploadingName] = useState('')
  const [uploadStatus, setUploadStatus] = useState(null)

  const notify = useCallback((type, text) => {
    setNotice({ type, text })
    setTimeout(() => setNotice((n) => (n && n.text === text ? null : n)), 5000)
  }, [])

  const checkHealth = useCallback(async () => {
    setHealth('checking')
    try {
      await api.health()
      setHealth('online')
    } catch {
      setHealth('offline')
    }
  }, [])

  useEffect(() => {
    checkHealth()
  }, [checkHealth])

  const logout = useCallback(() => {
    api.clearToken()
    setAuthed(false)
    setUser(null)
    setNotebooks([])
    setActiveId(null)
    setDocs(null)
    setSelectedFileIds([])
    setPresentations([])
    setInfographics([])
    setConversations([])
    setActiveConv(null)
    setMessages([])
  }, [])

  useEffect(() => {
    api.setUnauthorizedHandler(() => {
      logout()
      setAuthError('Session expired. Please sign in again.')
    })
  }, [logout])

  // Load user, notebooks, and supported types once signed in
  useEffect(() => {
    if (!authed) return
    let cancelled = false
      ; (async () => {
        setNbLoading(true)
        try {
          const [me, list, t] = await Promise.all([
            api.getMe(),
            api.listNotebooks(),
            api.getSupportedTypes(),
          ])
          if (cancelled) return
          setUser(me)
          setNotebooks(list)
          setTypes(t)
          setActiveId((cur) => cur ?? list[0]?.id ?? null)
        } catch (err) {
          if (!cancelled) notify('error', err.message)
        } finally {
          if (!cancelled) setNbLoading(false)
        }
      })()
    return () => {
      cancelled = true
    }
  }, [authed, notify])

  const activeConvId = activeConv?.id ?? null

  // Load ONLY documents belonging to the active chat (never shared across chats)
  const loadDocs = useCallback(
    async (convIdOverride = undefined, autoAddIds = []) => {
      const targetConvId = convIdOverride !== undefined ? convIdOverride : activeConvId
      if (activeId == null || targetConvId == null) {
        setDocs([])
        setSelectedFileIds([])
        initializedConvRef.current = null
        return
      }
      setDocsLoading(true)
      setDocsError('')
      try {
        const res = await api.listDocuments(activeId, {
          ...DEFAULT_FILTERS,
          conversationId: targetConvId,
        })
        const items = res.items || []
        setDocs(items)
        const usableIds = items.filter(isRagUsableDoc).map((d) => d.id)
        const usableSet = new Set(usableIds)

        setSelectedFileIds((prev) => {
          if (initializedConvRef.current !== targetConvId) {
            initializedConvRef.current = targetConvId
            return usableIds
          }
          const kept = prev.filter((id) => usableSet.has(id))
          const added = autoAddIds.filter((id) => usableSet.has(id) && !kept.includes(id))
          return [...kept, ...added]
        })
      } catch (err) {
        setDocsError(err.message)
      } finally {
        setDocsLoading(false)
      }
    },
    [activeId, activeConvId]
  )

  useEffect(() => {
    loadDocs()
  }, [loadDocs])

  // Load presentations for Studio panel
  const loadPresentations = useCallback(async () => {
    if (activeId == null) {
      setPresentations([])
      return
    }
    try {
      const list = await api.listPresentations(activeId)
      setPresentations(Array.isArray(list) ? list : [])
    } catch {
      setPresentations([])
    }
  }, [activeId])

  useEffect(() => {
    loadPresentations()
  }, [loadPresentations])

  // Load saved infographics strictly for the active chat
  const loadInfographics = useCallback(
    async (convIdOverride = undefined) => {
      const targetConvId = convIdOverride !== undefined ? convIdOverride : activeConvId
      if (activeId == null || targetConvId == null) {
        setInfographics([])
        return
      }
      try {
        const list = await api.listInfographics(activeId, targetConvId)
        setInfographics(Array.isArray(list) ? list : [])
      } catch {
        setInfographics([])
      }
    },
    [activeId, activeConvId]
  )

  useEffect(() => {
    loadInfographics()
  }, [loadInfographics])

  // Load conversations of active notebook
  useEffect(() => {
    openSeq.current++
    setActiveConv(null)
    setMessages([])
    setChatError('')
    setConversations([])
    if (activeId == null) return
    let cancelled = false
      ; (async () => {
        setConvLoading(true)
        try {
          const list = await api.listConversations(activeId)
          if (!cancelled) setConversations(list)
        } catch (err) {
          if (!cancelled) setChatError(err.message)
        } finally {
          if (!cancelled) setConvLoading(false)
        }
      })()
    return () => {
      cancelled = true
    }
  }, [activeId])

  const openConversation = async (id) => {
    const seq = ++openSeq.current
    setMsgLoading(true)
    setChatError('')
    setDocs([])
    setSelectedFileIds([])
    initializedConvRef.current = null
    try {
      const h = await api.getConversationHistory(id)
      if (seq !== openSeq.current) return
      setActiveConv(h.conversation)
      setMessages(h.messages)
    } catch (err) {
      if (seq === openSeq.current) setChatError(err.message)
    } finally {
      if (seq === openSeq.current) setMsgLoading(false)
    }
  }

  const reloadMessages = async () => {
    if (!activeConv) return
    const id = activeConv.id
    setMsgLoading(true)
    setChatError('')
    try {
      const list = await api.listMessages(id)
      if (activeConv && id === activeConv.id) setMessages(list)
    } catch (err) {
      setChatError(err.message)
    } finally {
      setMsgLoading(false)
    }
  }

  const newChat = () => {
    openSeq.current++
    setActiveConv(null)
    setMessages([])
    setDocs([])
    setSelectedFileIds([])
    setInfographics([])
    initializedConvRef.current = null
    setChatError('')
  }

  // Studio Outputs aggregated from DB-saved infographics, DB presentations, and chat analysis
  const studioItems = useMemo(() => {
    const items = []
    for (const info of infographics) {
      items.push({
        key: `info-db-${info.id}`,
        kind: 'infographic',
        title: info.title || `Infographic #${info.id}`,
        subtitle: info.source_filename
          ? `Source: ${displayFileName(info.source_filename)}`
          : info.created_at
            ? new Date(info.created_at).toLocaleString()
            : 'Saved in database',
        imageUrl: info.image_url,
      })
    }
    for (const p of presentations) {
      items.push({
        key: `pres-${p.id}`,
        kind: 'presentation',
        title: p.title || `Presentation #${p.id}`,
        subtitle: p.status === 'COMPLETED' ? 'Slides ready (.pptx)' : `Status: ${p.status}`,
        status: p.status,
        presentation: p,
      })
    }
    for (const m of [...messages].reverse()) {
      if (m.sender === 'user') continue
      if (m.feature === 'analysis') {
        const srcName = m.source_filename || extractAnalysisFilename(m.content)
        const chartUrl = m.image_url || m.imageUrl || null
        items.push({
          key: `msg-ana-${m.id}`,
          kind: 'analysis',
          title: srcName ? `Analysis · ${displayFileName(srcName)}` : `Data Analysis #${m.id}`,
          subtitle: chartUrl
            ? `Chart + report · ${new Date(m.timestamp).toLocaleTimeString()}`
            : new Date(m.timestamp).toLocaleTimeString(),
          messageId: m.id,
          imageUrl: chartUrl,
        })
      }
    }
    return items
  }, [infographics, presentations, messages])

  const jumpToMessage = (messageId) => {
    document
      .getElementById(`chat-msg-${messageId}`)
      ?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  // Poll a presentation job until it finishes
  const waitForPresentation = async (presId) => {
    for (let i = 0; i < 90; i++) {
      const p = await api.getPresentation(presId)
      if (p.status === 'COMPLETED' || p.status === 'FAILED' || p.status === 'CANCELLED') {
        return p
      }
      await new Promise((r) => setTimeout(r, 2000))
    }
    return api.getPresentation(presId)
  }

  // Unified send handler supporting all 4 Mode Pills
  const send = async (text, { mode = 'chat', singleFileId = null, sheet = null } = {}) => {
    if (sending || activeId == null) return false

    const allDocs = docs || []
    const usableDocs = allDocs.filter(isRagUsableDoc)

    setSending(true)
    setChatError('')

    const tempId = `pending-${Date.now()}`
    let shown = false

    try {
      let conv = activeConv
      if (!conv) {
        const prefix =
          mode === 'infographic'
            ? 'Infographic: '
            : mode === 'presentation'
              ? 'Presentation: '
              : mode === 'analysis'
                ? 'Analysis: '
                : ''
        conv = await api.createConversation(activeId, `${prefix}${text}`.slice(0, 48))
        setConversations((l) => [conv, ...l])
        setActiveConv(conv)
      }

      setMessages((m) => [
        ...m,
        {
          id: tempId,
          sender: 'user',
          content: text,
          feature: mode,
          timestamp: new Date().toISOString(),
          pending: true,
        },
      ])
      shown = true

      // 1) INFOGRAPHIC MODE (generated & saved into the database for THIS chat)
      if (mode === 'infographic') {
        const targetDoc = allDocs.find((d) => d.id === singleFileId) || null
        const res = await api.askAi(
          conv.id,
          text,
          'infographic',
          targetDoc ? targetDoc.id : null
        )
        await loadInfographics(conv.id)

        setMessages((m) =>
          m
            .map((x) =>
              x.id === tempId
                ? { ...res.user_message, feature: 'infographic' }
                : x
            )
            .concat(
              res.assistant_message
                ? [
                  {
                    ...res.assistant_message,
                    feature: 'infographic',
                    source_filename: targetDoc?.filename || res.sources?.[0] || null,
                  },
                ]
                : []
            )
        )

        if (res.error) setChatError(res.error)
        return true
      }

      // 2) PRESENTATION MODE (restricted strictly to THIS chat's documents)
      if (mode === 'presentation') {
        const targetDoc = allDocs.find((d) => d.id === singleFileId) || null
        const chatDocIds = allDocs
          .filter((d) => ['pdf', 'docx', 'txt'].includes((d.file_type || '').toLowerCase()))
          .map((d) => d.id)
        if (!targetDoc && chatDocIds.length === 0) {
          throw new Error('Upload a .pdf, .docx, or .txt document into this chat first.')
        }
        const topicText = text.length >= 3 ? text : `${text} overview`
        const created = await api.createPresentation(activeId, {
          topic: topicText.slice(0, 300),
          documentIds: targetDoc ? [targetDoc.id] : chatDocIds,
        })
        const finished = await waitForPresentation(created.id)
        await loadPresentations()

        if (finished.status === 'FAILED') {
          throw new Error(finished.error || 'Presentation generation failed.')
        }

        const savedUserMsg = await api.sendMessage(conv.id, text, 'presentation')
        const replyText =
          finished.status === 'COMPLETED'
            ? `Presentation "${finished.title}" is ready to download (.pptx).`
            : `Presentation "${finished.title}" started (status: ${finished.status}). Check Studio Outputs on the right.`
        const savedAssistant = await api.sendMessage(conv.id, replyText, 'presentation')

        setMessages((m) =>
          m
            .map((x) => (x.id === tempId ? { ...savedUserMsg, feature: 'presentation' } : x))
            .concat([
              {
                ...savedAssistant,
                feature: 'presentation',
                source_filename: targetDoc?.filename || null,
                presentation: finished,
              },
            ])
        )
        return true
      }

      // 3) DATA ANALYSIS MODE (Docker-sandboxed pandas analysis + chart persistence)
      if (mode === 'analysis') {
        const targetSheet = allDocs.find((d) => d.id === singleFileId)
        if (!targetSheet) {
          throw new Error('Select a .xlsx or .csv spreadsheet first.')
        }

        const result = await api.analyzeDocument(targetSheet.id, {
          question: text,
          sheet: sheet || null,
          conversationId: conv.id,
        })

        const sourceLabel = result.sheet
          ? `${targetSheet.filename} · ${result.sheet}`
          : targetSheet.filename
        const chartUrl =
          result.assistant_message?.image_url ||
          result.image_url ||
          (result.plot_png_base64 ? `data:image/png;base64,${result.plot_png_base64}` : null)

        const savedUserMsg =
          result.user_message || (await api.sendMessage(conv.id, text, 'analysis'))
        const savedAssistant =
          result.assistant_message ||
          (await api.sendMessage(conv.id, result.report_markdown || '', 'analysis'))

        setMessages((m) =>
          m
            .map((x) => (x.id === tempId ? { ...savedUserMsg, feature: 'analysis' } : x))
            .concat([
              {
                ...savedAssistant,
                feature: 'analysis',
                source_filename: sourceLabel,
                image_url: chartUrl,
              },
            ])
        )
        return true
      }

      // 4) DUAL-MODE CHAT:
      //    - activeSelectedIds.length > 0 -> Strict Selected-Files RAG (file_ids: [...])
      //    - activeSelectedIds.length === 0 -> Pure Conversational Chat (file_ids: [])
      const usableIdSet = new Set(usableDocs.map((d) => d.id))
      const activeSelectedIds = selectedFileIds.filter((id) => usableIdSet.has(id))
      const res = await api.askAi(conv.id, text, 'chat', activeSelectedIds)
      setMessages((m) =>
        m
          .map((x) =>
            x.id === tempId
              ? { ...res.user_message, feature: res.user_message.feature ?? 'chat' }
              : x
          )
          .concat(
            res.assistant_message
              ? [
                {
                  ...res.assistant_message,
                  sources: res.sources,
                  citations: res.assistant_message.citations?.length
                    ? res.assistant_message.citations
                    : res.citations || [],
                },
              ]
              : []
          )
      )

      if (res.error) setChatError(res.error)
      return true
    } catch (err) {
      if (shown) {
        setMessages((m) => m.filter((x) => x.id !== tempId))
      }
      const errMsg = err.code
        ? `${err.message} (Generated code: ${err.code.split('\n')[0].slice(0, 80)})`
        : err.message
      setChatError(errMsg)
      return false
    } finally {
      setSending(false)
    }
  }

  const renameConv = async (c) => {
    const title = window.prompt('Rename chat', c.title)?.trim()
    if (!title || title === c.title) return
    try {
      const updated = await api.renameConversation(c.id, title)
      setConversations((l) => l.map((x) => (x.id === c.id ? updated : x)))
      if (activeConv?.id === c.id) setActiveConv(updated)
      notify('success', 'Chat renamed.')
    } catch (err) {
      notify('error', err.message)
    }
  }

  const deleteConv = async (c) => {
    if (!window.confirm(`Delete chat "${c.title}" and its messages?`)) return
    try {
      await api.deleteConversation(c.id)
      setConversations((l) => l.filter((x) => x.id !== c.id))
      if (activeConv?.id === c.id) newChat()
      notify('success', 'Chat deleted.')
    } catch (err) {
      notify('error', err.message)
    }
  }

  const handleAuth = async (fn, email, password) => {
    setAuthBusy(true)
    setAuthError('')
    try {
      if (fn === 'register') await api.register(email, password)
      api.setToken(await api.login(email, password))
      setAuthed(true)
    } catch (err) {
      setAuthError(err.message)
    } finally {
      setAuthBusy(false)
    }
  }

  const createNotebook = async (title) => {
    try {
      const nb = await api.createNotebook(title)
      setNotebooks((l) => [...l, nb])
      setActiveId(nb.id)
      notify('success', `Notebook "${nb.title}" created.`)
      return true
    } catch (err) {
      notify('error', err.message)
      return false
    }
  }

  const renameNotebook = async (nb) => {
    const title = window.prompt('Rename notebook', nb.title)?.trim()
    if (!title || title === nb.title) return
    try {
      const updated = await api.updateNotebook(nb.id, title, nb.description)
      setNotebooks((l) => l.map((n) => (n.id === nb.id ? updated : n)))
      notify('success', 'Notebook renamed.')
    } catch (err) {
      notify('error', err.message)
    }
  }

  const deleteNotebook = async (nb) => {
    if (!window.confirm(`Delete notebook "${nb.title}", its documents and its chats?`)) return
    try {
      await api.deleteNotebook(nb.id)
      const rest = notebooks.filter((n) => n.id !== nb.id)
      setNotebooks(rest)
      if (activeId === nb.id) setActiveId(rest[0]?.id ?? null)
      notify('success', 'Notebook deleted.')
    } catch (err) {
      notify('error', err.message)
    }
  }

  const replaceDoc = (updated) =>
    setDocs((l) => (l ? l.map((d) => (d.id === updated.id ? updated : d)) : l))

  const deleteDoc = async (d) => {
    const cleanName = displayFileName(d.filename)
    if (!window.confirm(`Delete "${cleanName}"?`)) return
    try {
      await api.deleteDocument(d.id)
      setSelectedFileIds((prev) => prev.filter((id) => id !== d.id))
      notify('success', `"${cleanName}" removed.`)
      loadDocs()
    } catch (err) {
      notify('error', err.message)
    }
  }

  const reindexDoc = async (d) => {
    const cleanName = displayFileName(d.filename)
    setUploadStatus({ state: 'indexing', text: `Indexing ${cleanName}...` })
    try {
      const fresh = await api.reindexDocument(d.id)
      const freshName = displayFileName(fresh.filename)
      replaceDoc(fresh)
      if (fresh.status === 'COMPLETED') {
        setSelectedFileIds((prev) => (prev.includes(fresh.id) ? prev : [...prev, fresh.id]))
        setUploadStatus({ state: 'ready', text: `${freshName} ready` })
        setTimeout(() => setUploadStatus(null), 4000)
      } else {
        setUploadStatus({ state: 'error', text: `${freshName} failed` })
      }
    } catch (err) {
      setUploadStatus({ state: 'error', text: err.message })
      notify('error', err.message)
    }
  }

  // Auto-Ingest on Upload: creates the chat automatically if in "+ New chat",
  // and binds every uploaded file strictly to `conv.id` (never shared across chats).
  const uploadFiles = async (files) => {
    const active = notebooks.find((n) => n.id === activeId)
    if (!active || uploading || !files.length) return
    setUploading(true)
    const newlyIndexed = []

    let conv = activeConv
    try {
      if (!conv) {
        const baseTitle = files[0].name.replace(/\.[^.]+$/, '').trim() || 'New chat'
        conv = await api.createConversation(active.id, baseTitle.slice(0, 48))
        setConversations((l) => [conv, ...l])
        setActiveConv(conv)
        initializedConvRef.current = conv.id
      }

      for (const file of files) {
        const ext = (file.name.split('.').pop() || '').toLowerCase()
        const isSheet = SHEET_EXTS.has(ext)
        const rawLabel = displayFileName(file.name)
        setUploadingName(file.name)
        setUploadStatus({
          state: 'indexing',
          text: isSheet ? `Saving ${rawLabel} in DB...` : `Indexing ${rawLabel}...`,
        })
        try {
          const doc = await api.uploadDocument(active.id, file, '', conv.id)
          const docLabel = displayFileName(doc.filename)
          if (isSpreadsheetDoc(doc)) {
            setUploadStatus({ state: 'ready', text: `${docLabel} saved in DB` })
          } else if (doc.status === 'COMPLETED' || doc.status === 'UPLOADED') {
            newlyIndexed.push(doc.id)
            setUploadStatus({ state: 'ready', text: `${docLabel} ready` })
          } else if (doc.status === 'FAILED') {
            setUploadStatus({ state: 'error', text: `${docLabel} indexing failed` })
            notify('error', `${docLabel}: ${doc.error || 'Indexing failed'}`)
          } else {
            setUploadStatus({ state: 'ready', text: `${docLabel} (${doc.status})` })
          }
        } catch (err) {
          setUploadStatus({ state: 'error', text: `${rawLabel} failed` })
          notify('error', `${rawLabel}: ${err.message}`)
        }
      }
    } catch (err) {
      notify('error', err.message)
    } finally {
      setUploading(false)
      setUploadingName('')
    }

    if (conv) {
      await loadDocs(conv.id, newlyIndexed)
    }
    setTimeout(() => {
      setUploadStatus((cur) => (cur && cur.state !== 'indexing' ? null : cur))
    }, 4500)
  }

  const downloadDoc = async (d) => {
    try {
      await api.downloadDocument(d)
    } catch (err) {
      notify('error', err.message)
    }
  }

  const handleDownloadPresentation = async (pres) => {
    try {
      await api.downloadPresentation(pres)
    } catch (err) {
      notify('error', err.message)
    }
  }

  if (!authed) {
    return (
      <AuthForm
        busy={authBusy}
        error={authError}
        onLogin={(e, p) => handleAuth('login', e, p)}
        onRegister={(e, p) => handleAuth('register', e, p)}
      />
    )
  }

  const active = notebooks.find((n) => n.id === activeId) || null
  const accept = types ? types.extensions.map((e) => `.${e}`).join(',') : '.pdf,.docx,.txt,.xlsx,.csv'

  const topBanner = chatError
    ? { type: 'error', text: chatError, clear: () => setChatError('') }
    : docsError
      ? { type: 'error', text: docsError, clear: () => setDocsError('') }
      : notice
        ? { type: notice.type, text: notice.text, clear: () => setNotice(null) }
        : null

  return (
    <div className="relative h-screen w-screen flex bg-[#09090B] text-[#F4F4F5] overflow-hidden">
      {/* Global Top-of-Screen Banner for Errors & Notices */}
      {topBanner && (
        <div
          role="alert"
          onClick={topBanner.clear}
          className={`fixed top-3 left-1/2 -translate-x-1/2 z-50 flex max-w-2xl items-center gap-3 rounded-xl border px-4 py-2.5 text-xs font-medium shadow-2xl shadow-black/80 backdrop-blur-md cursor-pointer ${topBanner.type === 'error'
              ? 'border-red-500/60 bg-red-950/90 text-red-100'
              : 'border-[#3B82F6]/60 bg-[#14171F]/95 text-white'
            }`}
        >
          <span className="shrink-0 font-bold">
            {topBanner.type === 'error' ? '✕' : '✓'}
          </span>
          <span className="break-words leading-snug">{topBanner.text}</span>
          <button
            type="button"
            aria-label="Dismiss notification"
            onClick={(e) => {
              e.stopPropagation()
              topBanner.clear()
            }}
            className="ml-1 shrink-0 rounded px-1.5 py-0.5 text-current/70 hover:text-white cursor-pointer"
          >
            ×
          </button>
        </div>
      )}

      {/* Constant Left Sidebar: Notebooks + Chats */}
      <Sidebar
        health={health}
        onCheckHealth={checkHealth}
        notebooks={notebooks}
        activeId={activeId}
        loading={nbLoading}
        user={user}
        onSelect={(id) => setActiveId(id)}
        onCreate={createNotebook}
        onRename={renameNotebook}
        onDelete={deleteNotebook}
        conversations={conversations}
        activeConvId={activeConv?.id ?? null}
        convLoading={convLoading}
        onNewChat={newChat}
        onSelectConv={openConversation}
        onRenameConv={renameConv}
        onDeleteConv={deleteConv}
        onLogout={logout}
      />

      {/* Separated Center Chat Workspace (independent vertical scroll inside ChatWindow) */}
      <main className="flex-1 min-w-0 min-h-0 h-full flex flex-col overflow-hidden bg-[#09090B] p-3">
        <ChatWindow
          notebook={active}
          conversation={activeConv}
          messages={messages}
          loading={msgLoading}
          sending={sending}
          onSend={send}
          onRefresh={reloadMessages}
          onUpload={uploadFiles}
          uploading={uploading}
          uploadStatus={uploadStatus}
          accept={accept}
          docs={docs}
          selectedFileIds={selectedFileIds}
          onChangeSelectedIds={setSelectedFileIds}
          onDownloadPresentation={handleDownloadPresentation}
        />
      </main>

      {/* Constant Right Sidebar: Chat Sources & Studio */}
      <SourcesSidebar
        notebook={active}
        conversation={activeConv}
        docs={docs}
        loading={docsLoading}
        error={docsError}
        uploading={uploading}
        uploadingName={uploadingName}
        accept={accept}
        selectedFileIds={selectedFileIds}
        onChangeSelectedIds={setSelectedFileIds}
        onUpload={uploadFiles}
        onReindex={reindexDoc}
        onDownload={downloadDoc}
        onDelete={deleteDoc}
        onRefresh={() => loadDocs()}
        studioItems={studioItems}
        onDownloadPresentation={handleDownloadPresentation}
        onJumpToMessage={jumpToMessage}
      />
    </div>
  )
}
