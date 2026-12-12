import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import * as api from './services/api.js'
import {
  ARTIFACT_THEME,
  cleanPromptFallback,
  cleanSingleLine,
  displayFileName,
  extractInfographicTitleFromContent,
  extractPresentationTitleFromContent,
  resolveAnalysisGeneratedTitle,
} from './ui.js'
import AuthForm from './components/AuthForm.jsx'
import Sidebar from './components/Sidebar.jsx'
import ChatWindow from './components/ChatWindow.jsx'
import SourcesSidebar from './components/SourcesSidebar.jsx'
import {
  extractDeckGeneratedTitle,
  fetchPresentationDeckCached,
} from './components/PresentationCard.jsx'

const DEFAULT_FILTERS = { search: '', sort_by: 'uploaded_at', order: 'desc' }
const SHEET_EXTS = new Set(['csv', 'xlsx', 'xlsm', 'xls'])

const isSpreadsheetDoc = (d) =>
  Boolean(d?.stored_in_db || SHEET_EXTS.has((d?.file_type || '').toLowerCase()))

const isRagUsableDoc = (d) =>
  !isSpreadsheetDoc(d) && (d?.status === 'COMPLETED' || d?.status === 'UPLOADED')

function extractAnalysisMeta(content) {
  const text = String(content || '')
  const m = /^Analysis of \*\*(.+?)\*\*(?:\s*·\s*Sheet \*\*(.+?)\*\*)?/.exec(text)
  if (!m) return { filename: null, sheet: null }
  return { filename: m[1] || null, sheet: m[2] || null }
}

function extractPresentationIdFromMessage(m) {
  if (m?.presentation?.id != null) return Number(m.presentation.id)
  if (m?.presentationId != null) return Number(m.presentationId)
  const match = /^presentation:(\d+)$/i.exec(String(m?.artifact_path || ''))
  return match ? Number(match[1]) : null
}

function isGenericOutputTitle(title, kind) {
  const t = cleanSingleLine(title)
  if (!t) return true
  if (/^(untitled|output)$/i.test(t)) return true
  if (kind === 'infographic' && /^infographic(?:\s*#\d+)?$/i.test(t)) return true
  if (kind === 'presentation' && /^presentation(?:\s*#\d+)?$/i.test(t)) return true
  if (kind === 'analysis' && /^(data\s+)?analysis(?:\s*#\d+)?$/i.test(t)) return true
  return false
}

function formatFallbackTitleStamp(ts, fallbackId) {
  if (ts) {
    const d = new Date(ts)
    if (!Number.isNaN(d.getTime())) {
      const datePart = d.toLocaleDateString([], { month: 'short', day: 'numeric' })
      const timePart = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      return `${datePart}, ${timePart}`
    }
  }
  return fallbackId != null ? `#${fallbackId}` : 'Output'
}

function sanitizeDownloadBase(name, fallback) {
  const cleaned = cleanSingleLine(displayFileName(name))
    .replace(/[^a-zA-Z0-9._ -]+/g, '')
    .trim()
    .replace(/\s+/g, '-')
    .slice(0, 60)
  return cleaned || fallback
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
  const [deckTitlesById, setDeckTitlesById] = useState({})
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

  // Frontend-only workspace layout state (collapsible Right Sidebar + responsive drawers)
  const [rightSidebarOpen, setRightSidebarOpen] = useState(true)
  const [mobileLeftOpen, setMobileLeftOpen] = useState(false)
  const [mobileRightOpen, setMobileRightOpen] = useState(false)

  useEffect(() => {
    if (!mobileLeftOpen && !mobileRightOpen) return
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setMobileLeftOpen(false)
        setMobileRightOpen(false)
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [mobileLeftOpen, mobileRightOpen])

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

  // Resolve actual generated deck titles (`deck.presentation_title` / first slide title) for completed presentations
  // so both Chat Artifact Cards and Right Sidebar Studio Outputs show the generated title instead of raw prompts.
  useEffect(() => {
    const completed = presentations.filter(
      (p) => p.status === 'COMPLETED' && !deckTitlesById[p.id]
    )
    if (!completed.length) return
    let cancelled = false

    Promise.all(
      completed.map(async (p) => {
        try {
          const deck = await fetchPresentationDeckCached(p.id, p.updated_at)
          const gen = extractDeckGeneratedTitle(deck)
          return gen ? [p.id, gen] : null
        } catch {
          return null
        }
      })
    ).then((entries) => {
      if (cancelled) return
      const valid = entries.filter(Boolean)
      if (!valid.length) return
      setDeckTitlesById((prev) => {
        const next = { ...prev }
        for (const [id, title] of valid) {
          next[id] = title
        }
        return next
      })
    })

    return () => {
      cancelled = true
    }
  }, [presentations, deckTitlesById])

  // Live-poll any active (PENDING / RUNNING) presentations so in-chat progress stages update smoothly
  const activePresIdsKey = useMemo(
    () =>
      presentations
        .filter((p) => p.status === 'PENDING' || p.status === 'RUNNING')
        .map((p) => p.id)
        .sort((a, b) => a - b)
        .join(','),
    [presentations]
  )

  useEffect(() => {
    if (!activePresIdsKey) return
    const ids = activePresIdsKey.split(',').map(Number).filter(Boolean)
    let cancelled = false

    const tick = async () => {
      try {
        const updates = await Promise.all(
          ids.map((id) => api.getPresentation(id).catch(() => null))
        )
        if (cancelled) return
        const valid = updates.filter(Boolean)
        if (!valid.length) return

        const byId = new Map(valid.map((p) => [Number(p.id), p]))
        setPresentations((prev) =>
          prev.map((item) => byId.get(Number(item.id)) || item)
        )

        const newlyFinished = valid.filter(
          (p) => p.status !== 'PENDING' && p.status !== 'RUNNING'
        )
        for (const p of newlyFinished) {
          if (p.status === 'FAILED' && p.error) {
            setChatError(p.error)
          }
          const pConvId = p.options?.conversation_id
          if (activeConvId != null && (pConvId == null || Number(pConvId) === Number(activeConvId))) {
            api
              .listMessages(activeConvId)
              .then((list) => {
                if (!cancelled) setMessages(list)
              })
              .catch(() => {})
          }
        }
      } catch {
        // ignore transient poll errors
      }
    }

    const timer = setInterval(tick, 1500)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [activePresIdsKey, activeConvId])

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

  // Studio Outputs aggregated from DB-saved infographics, DB presentations, and chat analysis.
  // Synchronizes generated titles and in-chat message linkage across Chat Stream and Studio Outputs.
  const studioItems = useMemo(() => {
    const items = []
    const docById = new Map((docs || []).map((d) => [Number(d.id), d]))

    // Map presentation IDs and infographic artifact paths/URLs to in-chat messages
    const presMsgById = new Map()
    const infoMsgByArtifact = new Map()
    for (const m of messages) {
      if (m.sender === 'user') continue
      const pid = extractPresentationIdFromMessage(m)
      if (pid != null) {
        presMsgById.set(pid, m)
      }
      if (m.feature === 'infographic') {
        if (m.image_url) infoMsgByArtifact.set(String(m.image_url), m)
        if (m.artifact_path) infoMsgByArtifact.set(`/artifacts/${m.artifact_path}`, m)
      }
    }

    for (const info of infographics) {
      const rawFile = info.source_filename || null
      const sourceName = rawFile ? displayFileName(rawFile) : null
      const linkedMsg =
        (info.image_url && infoMsgByArtifact.get(String(info.image_url))) ||
        (info.file_path && infoMsgByArtifact.get(`/artifacts/${info.file_path}`)) ||
        null

      const rawInfoTitle = cleanSingleLine(info.title)
      const rawInfoPrompt = cleanSingleLine(info.prompt)
      const isTitleJustPrompt =
        Boolean(rawInfoTitle && rawInfoPrompt) &&
        rawInfoTitle.toLowerCase() === rawInfoPrompt.slice(0, 120).toLowerCase()

      const captionTitle = extractInfographicTitleFromContent(linkedMsg?.content)
      const genTitle =
        !isGenericOutputTitle(rawInfoTitle, 'infographic') && !isTitleJustPrompt
          ? rawInfoTitle
          : !isGenericOutputTitle(captionTitle, 'infographic')
            ? captionTitle
            : ''

      const resolvedTitle =
        genTitle ||
        cleanPromptFallback(rawInfoPrompt) ||
        sourceName ||
        `Infographic · ${formatFallbackTitleStamp(info.created_at, info.id)}`

      const isHtml = String(info.mime_type || '').toLowerCase().includes('html')
      const format = isHtml ? 'HTML' : 'PNG'

      items.push({
        key: `info-db-${info.id}`,
        id: info.id,
        kind: 'infographic',
        kindLabel: 'Infographic',
        title: resolvedTitle,
        sourceName,
        rawFilename: rawFile,
        format,
        timestamp: info.created_at || null,
        messageId: linkedMsg?.id ?? null,
        imageUrl: info.image_url || null,
        downloadName: `${sanitizeDownloadBase(resolvedTitle || sourceName, `infographic-${info.id}`)}.${format.toLowerCase()}`,
        searchExtra: [info.title, info.prompt, rawFile].filter(Boolean).join(' '),
      })
    }

    for (const p of presentations) {
      const pConvId = p.options?.conversation_id
      if (pConvId != null && activeConvId != null && Number(pConvId) !== Number(activeConvId)) {
        continue
      }
      if (activeConvId == null && pConvId != null) {
        continue
      }
      const linkedMsg = presMsgById.get(Number(p.id)) || null
      const optDocIds = Array.isArray(p.options?.document_ids)
        ? p.options.document_ids.map(Number)
        : []
      const matchedDocs = optDocIds.map((id) => docById.get(id)).filter(Boolean)

      let rawFile = linkedMsg?.source_filename || null
      let sourceName = rawFile ? displayFileName(rawFile) : null
      if (!sourceName && matchedDocs.length > 0) {
        rawFile = matchedDocs.map((d) => d.filename).join(', ')
        sourceName =
          matchedDocs.length === 1
            ? displayFileName(matchedDocs[0].filename)
            : `${displayFileName(matchedDocs[0].filename)} +${matchedDocs.length - 1}`
      }

      const rawPresTitle = cleanSingleLine(p.title)
      const rawTopic = cleanSingleLine(p.options?.topic)
      const isTitleJustTopic =
        Boolean(rawPresTitle && rawTopic) &&
        rawPresTitle.toLowerCase() === rawTopic.slice(0, 150).toLowerCase()

      const deckTitle =
        deckTitlesById[p.id] ||
        extractPresentationTitleFromContent(linkedMsg?.content) ||
        (!isGenericOutputTitle(rawPresTitle, 'presentation') && !isTitleJustTopic
          ? rawPresTitle
          : '')

      const ts = p.created_at || p.updated_at || null
      const resolvedTitle =
        deckTitle ||
        cleanPromptFallback(rawTopic || rawPresTitle) ||
        sourceName ||
        `Presentation · ${formatFallbackTitleStamp(ts, p.id)}`

      items.push({
        key: `pres-${p.id}`,
        id: p.id,
        kind: 'presentation',
        kindLabel: 'Presentation',
        title: resolvedTitle,
        sourceName,
        rawFilename: rawFile,
        format: 'PPTX',
        timestamp: ts,
        status: p.status,
        presentation: { ...p, generatedTitle: resolvedTitle },
        messageId: linkedMsg?.id ?? null,
        searchExtra: [resolvedTitle, p.title, p.options?.topic, rawFile, p.status]
          .filter(Boolean)
          .join(' '),
      })
    }

    for (let i = messages.length - 1; i >= 0; i--) {
      const m = messages[i]
      if (m.sender === 'user' || m.feature !== 'analysis') continue

      let pairedPrompt = ''
      for (let j = i - 1; j >= 0; j--) {
        const prev = messages[j]
        if (prev.sender !== 'user' && prev.feature === 'analysis') break
        if (prev.sender === 'user' && (prev.feature === 'analysis' || j === i - 1)) {
          pairedPrompt = cleanSingleLine(prev.content)
          break
        }
      }

      const parsed = extractAnalysisMeta(m.content)
      const rawFile = m.source_filename || parsed.filename || null
      const cleanBaseSource = rawFile ? displayFileName(rawFile) : null
      const sourceName =
        cleanBaseSource && parsed.sheet && !cleanBaseSource.includes(parsed.sheet)
          ? `${cleanBaseSource} · ${parsed.sheet}`
          : cleanBaseSource

      const resolvedTitle = resolveAnalysisGeneratedTitle(m, pairedPrompt, sourceName)
      const chartUrl = m.image_url || m.imageUrl || null
      const format = chartUrl ? 'PNG' : 'Report'

      items.push({
        key: `msg-ana-${m.id}`,
        id: m.id,
        kind: 'analysis',
        kindLabel: 'Analysis',
        title: resolvedTitle,
        sourceName,
        rawFilename: rawFile,
        format,
        timestamp: m.timestamp || null,
        messageId: m.id,
        imageUrl: chartUrl,
        downloadName: `${sanitizeDownloadBase(resolvedTitle || sourceName, `analysis-${m.id}`)}.png`,
        searchExtra: [resolvedTitle, pairedPrompt, rawFile, parsed.sheet, chartUrl ? 'chart png' : 'report table']
          .filter(Boolean)
          .join(' '),
      })
    }

    return items
  }, [infographics, presentations, deckTitlesById, messages, docs, activeConvId])

  const jumpToMessage = (messageId, kind = 'infographic') => {
    const el = document.getElementById(`chat-msg-${messageId}`)
    if (!el) return
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    const card = el.firstElementChild || el
    const ringColor =
      ARTIFACT_THEME[kind]?.highlightRgba || 'rgba(59, 130, 246, 0.78)'
    card.animate?.(
      [
        { boxShadow: `0 0 0 2px ${ringColor}` },
        { boxShadow: '0 0 0 0px rgba(0, 0, 0, 0)' },
      ],
      { duration: 1500, easing: 'ease-out' }
    )
  }

  // Hydrate presentation objects & synchronized generated titles onto all artifact messages in chat
  const hydratedMessages = useMemo(() => {
    if (!messages.length) return messages
    const presById = new Map(presentations.map((p) => [Number(p.id), p]))
    const studioByMsgId = new Map()
    for (const item of studioItems) {
      if (item.messageId != null) {
        studioByMsgId.set(Number(item.messageId), item)
      }
    }

    return messages.map((m, idx) => {
      if (m.sender === 'user') return m
      const studioMatch = studioByMsgId.get(Number(m.id)) || null
      const pid = extractPresentationIdFromMessage(m)

      if (m.feature === 'presentation' || pid != null) {
        const livePres = pid != null ? presById.get(pid) : null
        const genTitle =
          studioMatch?.title ||
          (pid != null ? deckTitlesById[pid] : null) ||
          extractPresentationTitleFromContent(m.content) ||
          cleanPromptFallback(livePres?.options?.topic || livePres?.title) ||
          null
        return {
          ...m,
          feature: 'presentation',
          presentationId: pid,
          presentation: livePres || m.presentation || null,
          generatedTitle: genTitle,
          source_filename: m.source_filename || studioMatch?.rawFilename || null,
        }
      }

      if (m.feature === 'infographic') {
        const genTitle =
          studioMatch?.title ||
          extractInfographicTitleFromContent(m.content) ||
          null
        return {
          ...m,
          generatedTitle: genTitle,
          downloadName: studioMatch?.downloadName || null,
          source_filename: m.source_filename || studioMatch?.rawFilename || null,
        }
      }

      if (m.feature === 'analysis') {
        let pairedPrompt = ''
        for (let j = idx - 1; j >= 0; j--) {
          const prev = messages[j]
          if (prev.sender !== 'user' && prev.feature === 'analysis') break
          if (prev.sender === 'user' && (prev.feature === 'analysis' || j === idx - 1)) {
            pairedPrompt = cleanSingleLine(prev.content)
            break
          }
        }
        const parsed = extractAnalysisMeta(m.content)
        const rawFile = m.source_filename || parsed.filename || null
        const sourceName = rawFile ? displayFileName(rawFile) : ''
        const genTitle =
          studioMatch?.title ||
          resolveAnalysisGeneratedTitle(m, pairedPrompt, sourceName)
        return {
          ...m,
          generatedTitle: genTitle,
          downloadName: studioMatch?.downloadName || null,
        }
      }

      return m
    })
  }, [messages, presentations, deckTitlesById, studioItems])

  // Unified send handler supporting all 4 Mode Pills
  const send = async (
    text,
    { mode = 'chat', singleFileId = null, sheet = null, presentationOptions = null } = {}
  ) => {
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

      // 2) PRESENTATION MODE (connected to Presentation API + live slide deck in chat)
      if (mode === 'presentation') {
        const targetDoc = allDocs.find((d) => d.id === singleFileId) || null
        const chatDocIds = allDocs
          .filter((d) =>
            ['pdf', 'docx', 'txt', 'csv', 'xlsx', 'xlsm'].includes(
              (d.file_type || '').toLowerCase()
            )
          )
          .map((d) => d.id)
        if (!targetDoc && chatDocIds.length === 0) {
          throw new Error(
            'Upload a document (.pdf, .docx, .txt) or spreadsheet (.csv, .xlsx) into this chat first.'
          )
        }
        const topicText = text.length >= 3 ? text : `${text} overview`
        const created = await api.createPresentation(activeId, {
          topic: topicText.slice(0, 300),
          numSlides: presentationOptions?.numSlides ?? 'auto',
          theme: presentationOptions?.theme || 'modern',
          documentIds: targetDoc ? [targetDoc.id] : chatDocIds,
          conversationId: conv.id,
        })

        setPresentations((prev) => [
          created,
          ...prev.filter((item) => Number(item.id) !== Number(created.id)),
        ])

        const freshMessages = await api.listMessages(conv.id)
        setMessages(freshMessages)

        if (created.status === 'FAILED') {
          setChatError(created.error || 'Presentation generation failed.')
        }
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
    <div className="relative h-screen w-screen flex bg-[#090D14] text-[#E2E8F0] overflow-hidden">
      {/* Global Top-of-Screen Banner for Errors & Notices */}
      {topBanner && (
        <div
          role="alert"
          onClick={topBanner.clear}
          className={`fixed top-3 left-1/2 -translate-x-1/2 z-50 flex max-w-2xl items-center gap-3 rounded-xl border px-4 py-2.5 text-xs font-medium shadow-2xl shadow-black/80 backdrop-blur-md cursor-pointer ${
            topBanner.type === 'error'
              ? 'border-red-500/50 bg-red-950/90 text-red-100'
              : 'border-[#3B82F6]/50 bg-[#1B2432]/95 text-[#E2E8F0]'
          }`}
        >
          <span
            className={`shrink-0 font-bold ${
              topBanner.type === 'error' ? 'text-red-400' : 'text-emerald-400'
            }`}
          >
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
            className="ml-1 shrink-0 rounded px-1.5 py-0.5 text-[#94A3B8] hover:text-white cursor-pointer"
          >
            ×
          </button>
        </div>
      )}

      {/* Responsive Backdrops for Mobile/Tablet Drawers */}
      {mobileLeftOpen && (
        <div
          aria-hidden="true"
          onClick={() => setMobileLeftOpen(false)}
          className="fixed inset-0 z-30 bg-black/60 backdrop-blur-xs md:hidden"
        />
      )}
      {mobileRightOpen && (
        <div
          aria-hidden="true"
          onClick={() => setMobileRightOpen(false)}
          className="fixed inset-0 z-30 bg-black/60 backdrop-blur-xs lg:hidden"
        />
      )}

      {/* Left Sidebar: Notebooks + Chats */}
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
        mobileOpen={mobileLeftOpen}
        onCloseMobile={() => setMobileLeftOpen(false)}
      />

      {/* Center Chat Workspace (expands smoothly when Right Sidebar is collapsed) */}
      <main className="flex-1 min-w-0 min-h-0 h-full flex flex-col overflow-hidden bg-[#090D14] p-2.5 sm:p-3 transition-all duration-200">
        <ChatWindow
          notebook={active}
          conversation={activeConv}
          messages={hydratedMessages}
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
          rightSidebarOpen={rightSidebarOpen}
          mobileRightOpen={mobileRightOpen}
          onToggleRightSidebar={() => setRightSidebarOpen((v) => !v)}
          onOpenMobileLeft={() => {
            setMobileRightOpen(false)
            setMobileLeftOpen((v) => !v)
          }}
          onOpenMobileRight={() => {
            setMobileLeftOpen(false)
            setMobileRightOpen((v) => !v)
          }}
        />
      </main>

      {/* Collapsible Right Sidebar: Chat Files & Studio */}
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
        desktopOpen={rightSidebarOpen}
        onToggleDesktop={() => setRightSidebarOpen((v) => !v)}
        mobileOpen={mobileRightOpen}
        onCloseMobile={() => setMobileRightOpen(false)}
      />
    </div>
  )
}
