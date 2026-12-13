// All communication with the FastAPI backend lives here.
// Every endpoint below exists and is mounted in backend/app/main.py:
//   GET  /                                   health check
//   POST /auth/register, POST /auth/login, GET /auth/me
//   POST/GET /notebooks/, PUT/DELETE /notebooks/{id}
//   POST/GET /documents, GET /documents/supported-types,
//   GET/PATCH/DELETE /documents/{id}, POST /documents/{id}/reindex, GET /documents/{id}/download
//   POST/GET /conversations, GET/PATCH/DELETE /conversations/{id},
//   POST/GET /conversations/{id}/messages, POST /conversations/{id}/ask (RAG answer)
//   POST /api/infographic/generate, POST /api/infographic/generate-image,
//   POST /api/infographic/render, POST /api/infographic/validate
//   POST/GET /notebooks/{id}/presentations, GET/DELETE /presentations/{id}, GET /presentations/{id}/download
//   POST /analysis/schema, POST /analysis/analyze,
//   GET  /analysis/documents/{id}/schema, POST /analysis/documents/{id}/analyze

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const TOKEN_KEY = 'lsn_token'

export const getBaseUrl = () => BASE_URL
export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

let onUnauthorized = () => {}
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn }

// ---- request log (method, path, status, time only: never bodies or tokens) ----
const logEntries = []
const logListeners = new Set()
let logId = 0
function pushLog(entry) {
  logEntries.unshift({ id: ++logId, at: new Date(), ...entry })
  if (logEntries.length > 40) logEntries.pop()
  logListeners.forEach((fn) => fn([...logEntries]))
}
export function subscribeLog(fn) {
  logListeners.add(fn)
  fn([...logEntries])
  return () => logListeners.delete(fn)
}

export class ApiError extends Error {
  constructor(message, status, code = null) {
    super(message)
    this.status = status
    this.code = code
  }
}

// FastAPI returns {"detail": "text"} for our errors and {"detail": [{loc, msg}, ...]} for 422.
function detailToText(detail, fallback) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc || []).slice(1).join('.') || 'field'}: ${d.msg}`).join('; ')
  }
  if (detail && typeof detail === 'object') {
    if (detail.details) {
      const d = typeof detail.details === 'string' ? detail.details : JSON.stringify(detail.details)
      return detail.error ? `${detail.error} ${d}` : d
    }
    if (detail.error) return detail.error
    if (detail.message) return detail.message
  }
  return fallback
}

async function request(path, { method = 'GET', json, form, urlencoded, auth = true, raw = false } = {}) {
  const headers = {}
  let body
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (urlencoded) {
    headers['Content-Type'] = 'application/x-www-form-urlencoded'
    body = new URLSearchParams(urlencoded)
  } else if (form) {
    body = form // the browser sets the multipart boundary itself
  }
  if (auth && getToken()) headers.Authorization = `Bearer ${getToken()}`

  const started = performance.now()
  const ms = () => Math.round(performance.now() - started)
  const logPath = path.split('?')[0]

  let res
  try {
    res = await fetch(`${BASE_URL}${path}`, { method, headers, body })
  } catch {
    pushLog({ method, path: logPath, status: 'network error', ok: false, ms: ms() })
    throw new ApiError(
      `Cannot reach the backend at ${BASE_URL}. Is it running? (If it is, check CORS_ORIGINS / the browser console.)`,
      0,
    )
  }

  pushLog({ method, path: logPath, status: res.status, ok: res.ok, ms: ms() })

  if (!res.ok) {
    let message = `Request failed (${res.status})`
    let errCode = null
    try {
      const data = await res.json()
      message = detailToText(data.detail, message)
      if (typeof data.code === 'string' && data.code.trim()) {
        errCode = data.code
      }
    } catch { /* body was not JSON */ }
    if (res.status === 401 && auth && getToken()) onUnauthorized()
    throw new ApiError(message, res.status, errCode)
  }

  if (res.status === 204) return null
  return raw ? res : res.json()
}

// ---- Health ----
export const health = () => request('/', { auth: false })

// ---- Auth ----
export const register = (email, password) =>
  request('/auth/register', { method: 'POST', json: { email, password }, auth: false })

export async function login(email, password) {
  const data = await request('/auth/login', {
    method: 'POST',
    urlencoded: { username: email, password },
    auth: false,
  })
  return data.access_token
}

export const getMe = () => request('/auth/me')

// ---- Notebooks ----
export const listNotebooks = () => request('/notebooks/')
export const createNotebook = (title, description) =>
  request('/notebooks/', { method: 'POST', json: { title, description: description || null } })
export const updateNotebook = (id, title, description) =>
  request(`/notebooks/${id}`, { method: 'PUT', json: { title, description: description || null } })
export const deleteNotebook = (id) => request(`/notebooks/${id}`, { method: 'DELETE' })

// ---- Documents ----
export const getSupportedTypes = () => request('/documents/supported-types')

export function listDocuments(
  notebookId,
  { conversationId, search, sort_by, order, limit = 200, offset = 0 } = {}
) {
  const q = new URLSearchParams({
    notebook_id: String(notebookId),
    limit: String(limit),
    offset: String(offset),
  })
  if (conversationId != null) q.set('conversation_id', String(conversationId))
  if (search) q.set('search', search)
  if (sort_by) q.set('sort_by', sort_by)
  if (order) q.set('order', order)
  return request(`/documents?${q}`)
}

export const getDocument = (id) => request(`/documents/${id}`)

export function uploadDocument(notebookId, file, description, conversationId = null) {
  const form = new FormData()
  form.append('notebook_id', String(notebookId))
  if (conversationId != null) {
    form.append('conversation_id', String(conversationId))
  }
  form.append('file', file)
  if (description) form.append('description', description)
  return request('/documents', { method: 'POST', form })
}

export const updateDocument = (id, patch) => request(`/documents/${id}`, { method: 'PATCH', json: patch })

export const reindexDocument = (id) => request(`/documents/${id}/reindex`, { method: 'POST' })

export const deleteDocument = (id) => request(`/documents/${id}`, { method: 'DELETE' })

export async function getDocumentBlob(doc) {
  const res = await request(`/documents/${doc.id}/download`, { raw: true })
  return res.blob()
}

export async function downloadDocument(doc) {
  const blob = await getDocumentBlob(doc)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = doc.filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

// ---- Conversations & messages ----
export const createConversation = (notebookId, title) =>
  request('/conversations', { method: 'POST', json: { notebook_id: notebookId, title } })
export const listConversations = (notebookId) =>
  request(`/conversations?notebook_id=${encodeURIComponent(notebookId)}&limit=100`)
export const getConversationHistory = (id) => request(`/conversations/${id}?limit=200`)
export const renameConversation = (id, title) =>
  request(`/conversations/${id}`, { method: 'PATCH', json: { title } })
export const deleteConversation = (id) => request(`/conversations/${id}`, { method: 'DELETE' })
export const listMessages = (id) => request(`/conversations/${id}/messages?limit=200`)
export const sendMessage = (id, content, feature = 'chat') =>
  request(`/conversations/${id}/messages`, { method: 'POST', json: { content, feature } })

// Dual-mode chat question:
//   fileSelection: non-empty Array -> sends file_ids: [...] (Strict Selected-Files RAG)
//   fileSelection: empty Array []  -> sends file_ids: []    (Pure Conversational Chat)
//   fileSelection: single ID       -> sends file_id: "..."
export const askAi = (id, content, feature = null, fileSelection = null) => {
  const payload = { content, feature }
  if (Array.isArray(fileSelection)) {
    payload.file_ids = fileSelection.map((fid) => String(fid))
  } else if (fileSelection != null && fileSelection !== 'all') {
    payload.file_id = String(fileSelection)
  }
  return request(`/conversations/${id}/ask`, {
    method: 'POST',
    json: payload,
  })
}

export const ragAsk = (question, { fileId = null, fileIds = null, notebookId = null, topK = 3 } = {}) =>
  request('/query/ask', {
    method: 'POST',
    json: {
      question,
      top_k: topK,
      ...(Array.isArray(fileIds) && fileIds.length > 0 ? { file_ids: fileIds.map(String) } : {}),
      ...(fileId != null && fileId !== 'all' ? { file_id: String(fileId) } : {}),
      ...(notebookId != null ? { notebook_id: Number(notebookId) } : {}),
    },
  })

// ---- Infographic ----
export const listInfographics = (notebookId, conversationId = null) => {
  const q = conversationId != null ? `?conversation_id=${encodeURIComponent(conversationId)}` : ''
  return request(`/api/infographic/notebooks/${notebookId}${q}`)
}

export const deleteInfographic = (infographicId) =>
  request(`/api/infographic/saved/${infographicId}`, { method: 'DELETE' })

export const validateInfographic = (plan) =>
  request('/api/infographic/validate', { method: 'POST', json: plan })

export const generateInfographic = (fileOrText) => {
  const form = new FormData()
  const file =
    fileOrText instanceof File
      ? fileOrText
      : new File(
          [fileOrText instanceof Blob ? fileOrText : new Blob([String(fileOrText)], { type: 'text/plain' })],
          'report.txt',
          { type: 'text/plain' }
        )
  form.append('file', file)
  return request('/api/infographic/generate', { method: 'POST', form })
}

export async function renderInfographic(plan, { format = 'png', scale = 2.0 } = {}) {
  const q = new URLSearchParams()
  if (format) q.set('format', format)
  if (scale) q.set('scale', String(scale))
  const res = await request(`/api/infographic/render?${q}`, {
    method: 'POST',
    json: plan,
    raw: true,
  })
  return res.blob()
}

export async function generateInfographicImage(
  fileOrText,
  {
    format = 'png',
    scale = 1.25,
    conversationId = null,
    documentId = null,
    withIllustration = true,
    withStepIcons = true,
    layout = 'auto',
    compact = false,
  } = {}
) {
  const form = new FormData()
  if (fileOrText instanceof File || fileOrText instanceof Blob) {
    const file =
      fileOrText instanceof File
        ? fileOrText
        : new File([fileOrText], 'report.txt', { type: fileOrText.type || 'text/plain' })
    form.append('file', file)
  } else if (fileOrText != null) {
    form.append('report', String(fileOrText))
  }
  const q = new URLSearchParams()
  if (format) q.set('format', format)
  if (scale) q.set('scale', String(scale))
  if (conversationId != null) q.set('conversation_id', String(conversationId))
  if (documentId != null) q.set('document_id', String(documentId))
  if (withIllustration != null) q.set('with_illustration', String(Boolean(withIllustration)))
  if (withStepIcons != null) q.set('with_step_icons', String(Boolean(withStepIcons)))
  if (layout) q.set('layout', layout)
  if (compact) q.set('compact', 'true')
  const res = await request(`/api/infographic/generate-image?${q}`, {
    method: 'POST',
    form,
    raw: true,
  })
  return res.blob()
}

// ---- Presentations ----
export const getPresentationOptions = () => request('/presentations/options')

export const listPresentations = (notebookId, conversationId = null) => {
  const q = conversationId != null ? `?conversation_id=${encodeURIComponent(conversationId)}` : ''
  return request(`/notebooks/${notebookId}/presentations${q}`)
}

export const createPresentation = (
  notebookId,
  {
    topic,
    title = null,
    numSlides = undefined,
    theme = undefined,
    audience = undefined,
    style = undefined,
    direction = undefined,
    includeSourcesSlide = undefined,
    imageMode = undefined,
    maxImages = undefined,
    imagePromptLlm = undefined,
    documentIds = null,
    conversationId = null,
  }
) => {
  const json = { topic }
  if (title) json.title = title
  if (numSlides !== undefined) json.num_slides = numSlides
  if (theme) json.theme = theme
  if (audience) json.audience = audience
  if (style) json.style = style
  if (direction) json.direction = direction
  if (includeSourcesSlide !== undefined) json.include_sources_slide = Boolean(includeSourcesSlide)
  if (imageMode) json.image_mode = imageMode
  if (maxImages !== undefined) json.max_images = Number(maxImages)
  if (imagePromptLlm !== undefined) json.image_prompt_llm = Boolean(imagePromptLlm)
  if (Array.isArray(documentIds) && documentIds.length > 0) {
    json.document_ids = documentIds.map(Number)
  }
  if (conversationId != null) {
    json.conversation_id = Number(conversationId)
  }
  return request(`/notebooks/${notebookId}/presentations`, {
    method: 'POST',
    json,
  })
}

export const regenerateSlideImage = (presentationId, slideNumber, controls = {}) =>
  request(`/presentations/${presentationId}/slides/${slideNumber}/image/regenerate`, {
    method: 'POST',
    json: controls,
  })

export const getPresentation = (presentationId) =>
  request(`/presentations/${presentationId}`)

export const getPresentationDeck = (presentationId) =>
  request(`/presentations/${presentationId}/deck`)

export const updatePresentationDeck = (presentationId, deck) =>
  request(`/presentations/${presentationId}/deck`, {
    method: 'PUT',
    json: deck,
  })

export const deletePresentation = (presentationId) =>
  request(`/presentations/${presentationId}`, { method: 'DELETE' })

export async function downloadPresentation(presentation) {
  const res = await request(`/presentations/${presentation.id}/download`, { raw: true })
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${(presentation.title || 'presentation').slice(0, 80)}.pptx`
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

// ---- Spreadsheet Data Analysis ----
export function getSpreadsheetSchema(fileBlob, filename, { sheet = null } = {}) {
  const form = new FormData()
  const file =
    fileBlob instanceof File
      ? fileBlob
      : new File([fileBlob], filename, { type: fileBlob.type || 'application/octet-stream' })
  form.append('file', file)
  if (sheet) form.append('sheet', sheet)
  return request('/analysis/schema', { method: 'POST', form })
}

export function analyzeSpreadsheet(fileBlob, filename, question, { sheet = null, showPrompt = false } = {}) {
  const form = new FormData()
  const file =
    fileBlob instanceof File
      ? fileBlob
      : new File([fileBlob], filename, { type: fileBlob.type || 'application/octet-stream' })
  form.append('file', file)
  form.append('question', question)
  if (sheet) form.append('sheet', sheet)
  if (showPrompt) form.append('show_prompt', 'true')
  return request('/analysis/analyze', { method: 'POST', form })
}

export function getDocumentAnalysisSchema(documentId, { sheet = null, conversationId = null } = {}) {
  const q = new URLSearchParams()
  if (sheet) q.set('sheet', sheet)
  if (conversationId != null) q.set('conversation_id', String(conversationId))
  const qs = q.toString()
  return request(`/analysis/documents/${documentId}/schema${qs ? `?${qs}` : ''}`)
}

export function analyzeDocument(
  documentId,
  { question, sheet = null, conversationId = null, showPrompt = false }
) {
  return request(`/analysis/documents/${documentId}/analyze`, {
    method: 'POST',
    json: {
      question,
      ...(sheet ? { sheet } : {}),
      ...(conversationId != null ? { conversation_id: Number(conversationId) } : {}),
      ...(showPrompt ? { show_prompt: true } : {}),
    },
  })
}
