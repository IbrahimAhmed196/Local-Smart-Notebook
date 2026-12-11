import { useState } from 'react'
import { btnPrimary, errorBox, inputCls } from '../ui.js'

// Minimal workspace sign-in / registration screen using the dark slate & blue palette.
export default function AuthForm({ onLogin, onRegister, busy, error }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  const submit = (e) => {
    e.preventDefault()
    if (mode === 'login') onLogin(email.trim(), password)
    else onRegister(email.trim(), password)
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#090D14] px-4 text-[#E2E8F0]">
      <form
        onSubmit={submit}
        className="w-full max-w-sm rounded-2xl border border-[#263449] bg-[#111827] p-6 space-y-5 shadow-2xl shadow-black/50"
      >
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#3B82F6]/35 bg-[#3B82F6]/15 text-[#3B82F6]">
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              className="h-5 w-5"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M6.5 3.75h10A2.25 2.25 0 0 1 18.75 6v12A2.25 2.25 0 0 1 16.5 20.25h-10A1.75 1.75 0 0 1 4.75 18.5v-13A1.75 1.75 0 0 1 6.5 3.75Z"
              />
              <path strokeLinecap="round" strokeLinejoin="round" d="M8.5 8.25h6.5M8.5 12h4.5" />
            </svg>
          </div>
          <div>
            <h1 className="text-base font-semibold text-[#E2E8F0] leading-tight">
              Local Smart Notebook
            </h1>
            <p className="text-xs text-[#94A3B8]">Private local AI document workspace</p>
          </div>
        </div>

        <div className="space-y-3.5">
          <label className="block text-xs font-medium text-[#94A3B8]">
            <span>Email address</span>
            <input
              type="email"
              required
              autoComplete="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={`${inputCls} mt-1.5`}
            />
          </label>

          <label className="block text-xs font-medium text-[#94A3B8]">
            <span>
              Password {mode === 'register' && <span className="text-[#94A3B8]/80">(8+ characters)</span>}
            </span>
            <input
              type="password"
              required
              minLength={mode === 'register' ? 8 : undefined}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={`${inputCls} mt-1.5`}
            />
          </label>
        </div>

        {error && <p className={errorBox}>✕ {error}</p>}

        <button type="submit" disabled={busy} className={`${btnPrimary} w-full py-2.5`}>
          {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
        </button>

        <button
          type="button"
          onClick={() => setMode(mode === 'login' ? 'register' : 'login')}
          className="w-full text-xs font-medium text-[#94A3B8] hover:text-[#E2E8F0] transition duration-150 cursor-pointer"
        >
          {mode === 'login' ? 'No account yet? Register' : 'Already have an account? Sign in'}
        </button>
      </form>
    </div>
  )
}
