import { useRef, useState } from 'react'
import type { FormEvent, DragEvent } from 'react'
import { createPaste } from './api/pastes'
import type { PasteCreateRequest, PasteCreateResponse } from './types/paste'
import './App.css'

type Theme = 'light' | 'dark'
interface FormErrors { content?: string; ttl?: string; maxViews?: string }
interface SharedPaste { result: PasteCreateResponse; submitted: PasteCreateRequest }

function validateOptionalInteger(value: string, label: string, max = Number.MAX_SAFE_INTEGER): string | undefined {
  if (value.trim() === '') return undefined
  const number = Number(value)
  if (!/^\d+$/.test(value) || !Number.isSafeInteger(number) || number < 1) {
    return `${label} must be a positive whole number.`
  }
  if (number > max) return `${label} must not exceed ${max}.`
}

function App() {
  const [theme, setTheme] = useState<Theme>(() => document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light')
  const [content, setContent] = useState('')
  const [ttl, setTtl] = useState('')
  const [maxViews, setMaxViews] = useState('')
  const [errors, setErrors] = useState<FormErrors>({})
  const [apiError, setApiError] = useState('')
  const [inputNotice, setInputNotice] = useState('')
  const [loading, setLoading] = useState(false)
  const [reading, setReading] = useState(false)
  const [shared, setShared] = useState<SharedPaste | null>(null)
  const [copied, setCopied] = useState(false)
  const [copyError, setCopyError] = useState('')
  const [dragging, setDragging] = useState(false)
  const submittingRef = useRef(false)
  const readingRef = useRef(false)
  const dragDepth = useRef(0)
  const fileRef = useRef<HTMLInputElement>(null)
  const editorRef = useRef<HTMLTextAreaElement>(null)
  const linkInputRef = useRef<HTMLInputElement>(null)
  const busy = loading || reading
  const result = shared?.result

  function toggleTheme() {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', next === 'dark' ? '#141311' : '#faf9f5')
    setTheme(next)
    try { localStorage.setItem('pastebin-theme', next) } catch { /* Theme still works for this page. */ }
  }

  function updateContent(value: string) {
    setContent(value)
    setErrors(previous => ({ ...previous, content: undefined }))
    setInputNotice('')
  }

  async function readFile(file: File) {
    if (submittingRef.current || readingRef.current || shared) return
    readingRef.current = true
    setReading(true)
    setInputNotice('')
    try {
      const text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
      if (text.includes('\x00')) throw new Error('Binary file')
      updateContent(text)
      setInputNotice(`Loaded ${file.name}`)
    } catch {
      setInputNotice('Could not read this file as UTF-8 text. Choose a text or code file.')
    } finally {
      readingRef.current = false
      setReading(false)
    }
  }

  async function pasteFromClipboard() {
    if (submittingRef.current || readingRef.current) return
    readingRef.current = true
    setReading(true)
    try {
      const text = await navigator.clipboard.readText()
      const editor = editorRef.current
      const start = editor?.selectionStart ?? content.length
      const end = editor?.selectionEnd ?? start
      updateContent(content.slice(0, start) + text + content.slice(end))
    } catch {
      setInputNotice('Clipboard access unavailable. Use Ctrl+V or Cmd+V in the editor.')
    } finally {
      readingRef.current = false
      setReading(false)
      requestAnimationFrame(() => editorRef.current?.focus())
    }
  }

  function handleDrop(event: DragEvent<HTMLElement>) {
    event.preventDefault()
    dragDepth.current = 0
    setDragging(false)
    if (shared || busy) return
    if (event.dataTransfer.files.length > 1) {
      setInputNotice('Choose one text file at a time.')
      return
    }
    const file = event.dataTransfer.files[0]
    if (file) void readFile(file)
    else if (event.dataTransfer.types.includes('text/plain')) updateContent(event.dataTransfer.getData('text/plain'))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submittingRef.current || readingRef.current) return
    setApiError('')
    const nextErrors: FormErrors = {}
    if (!content.trim()) nextErrors.content = 'Paste content is required.'
    else if (content.includes('\x00')) nextErrors.content = 'Paste content cannot contain null characters.'
    const ttlError = validateOptionalInteger(ttl, 'Expiration')
    const viewsError = validateOptionalInteger(maxViews, 'Maximum views', 2147483647)
    if (ttlError) nextErrors.ttl = ttlError
    if (viewsError) nextErrors.maxViews = viewsError
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length) return
    const payload: PasteCreateRequest = { content }
    if (ttl.trim() !== '') payload.ttl_seconds = Number(ttl)
    if (maxViews.trim() !== '') payload.max_views = Number(maxViews)
    submittingRef.current = true
    setLoading(true)
    try {
      const paste = await createPaste(payload)
      setShared({ result: paste, submitted: payload })
      setCopied(false)
      setCopyError('')
    } catch (error) {
      setApiError(error instanceof Error ? error.message : 'Something went wrong. Please try again.')
    } finally {
      submittingRef.current = false
      setLoading(false)
    }
  }

  async function handleCopy() {
    if (!result) return
    setCopyError('')
    try {
      await navigator.clipboard.writeText(result.url)
      setCopied(true)
    } catch {
      setCopied(false)
      linkInputRef.current?.focus()
      linkInputRef.current?.select()
      setCopyError('Automatic copying unavailable. The link is selected for manual copying.')
    }
  }

  function handleReset() {
    setShared(null)
    setContent('')
    setTtl('')
    setMaxViews('')
    setErrors({})
    setApiError('')
    setInputNotice('')
    setCopied(false)
    setCopyError('')
    requestAnimationFrame(() => editorRef.current?.focus())
  }

  const limits = shared ? [
    shared.submitted.max_views !== undefined ? `${shared.submitted.max_views} view${shared.submitted.max_views === 1 ? '' : 's'}` : '',
    shared.submitted.ttl_seconds !== undefined ? `${shared.submitted.ttl_seconds}s TTL` : '',
  ].filter(Boolean).join(' · ') || 'Unlimited' : ''

  return (
    <div className="app">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Pastebin-Lite">
          <span className="brand-mark" aria-hidden="true">P</span>
          <span className="wordmark">PASTEBIN<span className="signature">Lite</span></span>
        </a>
        <div className="header-actions">
          <span className="pill header-status"><span className="dot" /> Plain text · Zero bloat</span>
          <button type="button" className="theme-switch" onClick={toggleTheme} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`} title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}>{theme === 'light' ? '☾' : '☀'}</button>
        </div>
      </header>
      <main className="main-container">
        <div className="studio-label"><span>THE PASTE STUDIO</span><span>01 / TEXT & CODE</span></div>
        <section className={`studio-card${dragging ? ' dragging' : ''}${shared ? ' share-ready' : ''}`} aria-labelledby="studio-heading" aria-busy={busy}
          onDragEnter={event => { event.preventDefault(); if (!shared && !busy) { dragDepth.current++; setDragging(true) } }}
          onDragOver={event => event.preventDefault()}
          onDragLeave={event => { event.preventDefault(); dragDepth.current = Math.max(0, dragDepth.current - 1); if (!dragDepth.current) setDragging(false) }}
          onDrop={handleDrop}>
          <div className="card-top">
            <span className={`icon-tile${shared ? ' success-tile' : ''}`} aria-hidden="true">{shared ? '✓' : '+'}</span>
            <span className="pill limit-pill" title={shared ? 'Limits at creation; not a live availability check' : undefined}>{shared ? `Link active · ${limits}` : 'Ephemeral drop'}</span>
          </div>
          <h1 id="studio-heading" aria-live="polite">{shared ? 'Paste ready to share.' : 'Drop anything.'}</h1>
          <p className="intro">{shared ? 'Your link is live. Copy it or open the snippet directly.' : 'Paste code, logs, or notes — or drop a text file. Set it to vanish.'}</p>
          {shared && result ? (
            <div className="state-content" key="share">
              <label htmlFor="share-url">Your share link</label>
              <div className="url-bar">
                <input id="share-url" ref={linkInputRef} readOnly value={result.url} onFocus={event => event.target.select()} />
                <button className="button primary" type="button" aria-live="polite" onClick={handleCopy}>{copied ? '✓ Copied!' : 'Copy Link'}</button>
                <a className="button secondary" href={result.url}>Open Paste ↗</a>
                <button className="button secondary" type="button" onClick={handleReset}>+ New paste</button>
              </div>
              {copyError && <p className="quiet" role="alert">{copyError}</p>}
              <div className="snippet-label"><span>SUBMITTED SNIPPET</span><span>LOCAL PREVIEW</span></div>
              <pre className="snippet" tabIndex={0}>{shared.submitted.content}</pre>
              <p className="quiet">Opening a view-limited paste consumes one view.</p>
            </div>
          ) : (
            <form className="state-content" key="create" onSubmit={handleSubmit} noValidate>
              <div className="quick-actions">
                <input ref={fileRef} type="file" hidden accept="text/*,.txt,.md,.csv,.log,.json,.xml,.yaml,.yml,.toml,.js,.jsx,.ts,.tsx,.html,.css,.py,.rb,.java,.go,.rs,.c,.h,.cpp,.cs,.php,.sql,.sh" onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; if (file) void readFile(file) }} />
                <button className="button secondary compact" type="button" disabled={busy} onClick={() => fileRef.current?.click()}>↑ Choose file</button>
                <button className="button secondary compact" type="button" disabled={busy} onClick={() => void pasteFromClipboard()}>Paste <kbd>Ctrl</kbd> <kbd>V</kbd></button>
                <span className="quiet drop-hint">or drop a text file here</span>
              </div>
              <label className="sr-only" htmlFor="content">Paste content</label>
              <textarea id="content" ref={editorRef} value={content} onChange={event => updateContent(event.target.value)} placeholder="Your words go here..." spellCheck={false} disabled={busy} aria-invalid={Boolean(errors.content)} aria-describedby={errors.content ? 'content-error' : undefined} />
              <div className="editor-meta"><span>Plain text · UTF-8</span><span>{content.length.toLocaleString()} characters</span></div>
              {errors.content && <p className="field-error" id="content-error" role="alert">{errors.content}</p>}
              {inputNotice && <p className="quiet" role="status">{inputNotice}</p>}
              <div className="options-grid">
                <div className="field">
                  <label htmlFor="ttl">Expiration (seconds) <span className="optional">Optional</span></label>
                  <input id="ttl" type="text" inputMode="numeric" value={ttl} placeholder="No expiration" disabled={busy} aria-invalid={Boolean(errors.ttl)} aria-describedby={errors.ttl ? 'ttl-error' : undefined} onChange={event => { setTtl(event.target.value); setErrors(previous => ({ ...previous, ttl: undefined })) }} />
                  <div className="presets">{[['1m','60'],['10m','600'],['1h','3600']].map(([label,value]) => <button key={value} type="button" disabled={busy} className="preset" aria-pressed={ttl === value} onClick={() => { setTtl(ttl === value ? '' : value); setErrors(previous => ({ ...previous, ttl: undefined })) }}>{label}</button>)}</div>
                  {errors.ttl && <p className="field-error" id="ttl-error" role="alert">{errors.ttl}</p>}
                </div>
                <div className="field">
                  <label htmlFor="maxViews">Maximum views <span className="optional">Optional</span></label>
                  <input id="maxViews" type="text" inputMode="numeric" value={maxViews} placeholder="Unlimited" disabled={busy} aria-invalid={Boolean(errors.maxViews)} aria-describedby={errors.maxViews ? 'views-error' : undefined} onChange={event => { setMaxViews(event.target.value); setErrors(previous => ({ ...previous, maxViews: undefined })) }} />
                  <div className="presets">{['1','5','10'].map(value => <button key={value} type="button" disabled={busy} className="preset" aria-pressed={maxViews === value} onClick={() => { setMaxViews(maxViews === value ? '' : value); setErrors(previous => ({ ...previous, maxViews: undefined })) }}>{value}x</button>)}</div>
                  {errors.maxViews && <p className="field-error" id="views-error" role="alert">{errors.maxViews}</p>}
                </div>
              </div>
              {apiError && <div className="api-error" role="alert"><strong>Unable to create paste</strong><p>{apiError}</p></div>}
              <div className="submit-row">
                <button className="button primary create-button" type="submit" disabled={busy}>
                  {loading ? <><span className="spinner" aria-hidden="true" />Creating link...</> : reading ? 'Reading text…' : 'Create share link →'}
                </button>
                <span className="quiet security-note"><span className="dot" /> Escaped &amp; no-store cached</span>
              </div>
            </form>
          )}
        </section>
        <aside className="trust-strip" aria-label="Pastebin features"><span className="pill">⚡ Instant &amp; Accountless</span><span className="pill">◷ Self-Destruct Limits</span><span className="pill">◇ HTML-Escaped Output</span></aside>
        <p className="privacy-note">Anyone with the link can read your paste. Avoid sharing secrets.</p>
      </main>
      <footer>Pastebin-Lite. <span>Made for the things worth sharing.</span></footer>
    </div>
  )
}

export default App
