
import { useState } from 'react'
import {
  Leaf,
  Mail,
  Lock,
  User,
  Sparkles,
  Eye,
  EyeOff,
} from 'lucide-react'

import { api } from './api'
import './Auth.css'

export default function Auth({ onAuthenticated }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      if (mode === 'register') {
        await api.register(email, password, name)
      }

      const result = await api.login(email, password)

      sessionStorage.setItem('twiggy_token', result.access_token)

      const user = await api.me()

      onAuthenticated(user)
    } catch (err) {
      sessionStorage.removeItem('twiggy_token')
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  function switchMode() {
    setMode(mode === 'login' ? 'register' : 'login')
    setError('')
    setPassword('')
    setShowPassword(false)
  }

  return (
    <div className="auth-screen">
      <div className="auth-card">

        {/* BRAND */}
        <div className="auth-brand">
          <div className="auth-logo">
            <Leaf size={29} />
          </div>

          <span>twiggy</span>
          <small>YOUR PERSONAL GENIE</small>
        </div>

        {/* HEADING */}
        <div className="auth-heading-icon">
          <Sparkles size={21} />
        </div>

        <h1>
          {mode === 'login'
            ? 'Welcome back.'
            : 'Create your space.'}
        </h1>

        <p className="auth-description">
          {mode === 'login'
            ? 'Your little corner of possibility is waiting.'
            : 'Let’s make something wonderful together.'}
        </p>

        {/* FORM */}
        <form onSubmit={handleSubmit}>

          {/* NAME */}
          {mode === 'register' && (
            <label className="auth-field">
              <span>Your name</span>

              <div className="auth-input">
                <User size={18} />

                <input
                  type="text"
                  value={name}
                  onChange={e => setName(e.target.value)}
                  placeholder="Your name"
                  required
                />
              </div>
            </label>
          )}

          {/* EMAIL */}
          <label className="auth-field">
            <span>Email address</span>

            <div className="auth-input">
              <Mail size={18} />

              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
              />
            </div>
          </label>

          {/* PASSWORD */}
          <label className="auth-field">
            <span>Password</span>

            <div className="auth-input">
              <Lock size={18} />

              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="At least 8 characters"
                minLength={mode === 'register' ? 8 : undefined}
                required
              />

              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword(!showPassword)}
                aria-label={
                  showPassword ? 'Hide password' : 'Show password'
                }
                title={
                  showPassword ? 'Hide password' : 'Show password'
                }
              >
                {showPassword
                  ? <EyeOff size={19} />
                  : <Eye size={19} />}
              </button>
            </div>
          </label>

          {/* ERROR */}
          {error && (
            <div className="auth-error">
              {error}
            </div>
          )}

          {/* SUBMIT */}
          <button
            type="submit"
            className="auth-submit"
            disabled={loading}
          >
            {loading
              ? 'Please wait...'
              : mode === 'login'
                ? 'Sign in'
                : 'Create account'}
          </button>

        </form>

        {/* SWITCH LOGIN / REGISTER */}
        <div className="auth-switch">
          {mode === 'login'
            ? "Don't have an account?"
            : 'Already have an account?'}

          <button
            type="button"
            onClick={switchMode}
          >
            {mode === 'login'
              ? 'Create one'
              : 'Sign in'}
          </button>
        </div>

        {/* FOOTER */}
        <p className="auth-footer">
          A little magic, a lot of possibility.
        </p>

      </div>
    </div>
  )
}
