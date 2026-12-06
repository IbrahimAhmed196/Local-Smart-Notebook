import { useState } from 'react'
import { btnPrimary, errorBox, inputCls } from '../ui.js'

// The backend protects every endpoint except register/login, so a minimal sign-in is unavoidable.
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
    <div className="min-h-screen flex items-center justify-center bg-[#09090B] px-4 text-[#F4F4F5]">
      <form
        onSubmit={submit}
        className="w-full max-w-sm rounded-2xl border border-[#1F2430] bg-[#111318] p-6 space-y-4 shadow-2xl shadow-black/60"
      >
        <div className="flex items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#3B82F6]" />
          <h1 className="text-lg font-semibold text-white">Local Smart Notebook</h1>
        </div>

        <label className="block text-sm">
          <span className="text-[#9CA3AF]">Email</span>
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={`${inputCls} mt-1`}
          />
        </label>

        <label className="block text-sm">
          <span className="text-[#9CA3AF]">
            Password {mode === 'register' && <span className="text-[#9CA3AF]">(8+ characters)</span>}
          </span>
          <input
            type="password"
            required
            minLength={mode === 'register' ? 8 : undefined}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={`${inputCls} mt-1`}
          />
        </label>

        {error && <p className={errorBox}>✕ {error}</p>}

        <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
          {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Register and sign in'}
        </button>

        <button
          type="button"
          onClick={() => setMode(mode === 'login' ? 'register' : 'login')}
          className="w-full text-sm text-[#9CA3AF] hover:text-white transition cursor-pointer"
        >
          {mode === 'login' ? 'No account? Register' : 'Have an account? Sign in'}
        </button>
      </form>
    </div>
  )
}
