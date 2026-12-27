
import { useState } from 'react'
import {
  Leaf,
  Mail,
  Lock,
  User,
  Eye,
  EyeOff,
} from 'lucide-react'

import { api } from './api'
import twiggyIllustration from './assets/twiggy-auth-illustration.svg'
import twiggyRestaurantIllustration from './assets/twiggy-restaurant-illustration.svg'
import './Auth.css'

export default function Auth({ onAuthenticated }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      if (mode === 'register') {
        await api.register(email, password, name)
        setMode('login')
        setName('')
        setEmail('')
        setPassword('')
        setShowPassword(false)
        setSuccess('Account created successfully. Please sign in.')
        return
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
    setMode(currentMode => currentMode === 'login' ? 'register' : 'login')
    setName('')
    setEmail('')
    setError('')
    setPassword('')
    setSuccess('')
    setShowPassword(false)
  }

  return (
    <div className="auth-screen">
      <section
        className={`auth-illustration auth-illustration-${mode}`}
        aria-label={mode === 'login' ? 'Twiggy Genie kitchen illustration' : 'Twiggy Genie restaurant illustration'}
      >
        <div className="auth-art-brand">
          <div className="auth-art-logo" aria-hidden="true">
            <Leaf size={24} strokeWidth={2.4} />
          </div>
          <div>
            <span>twiggy</span>
            <small>GENIE</small>
          </div>
        </div>

        <div className="auth-art-copy">
          <p>{mode === 'login' ? 'Your kitchen wishes' : 'Pull up a chair'}</p>
          <h2>
            {mode === 'login'
              ? 'Made wonderfully real.'
              : 'There’s room at our table.'}
          </h2>
        </div>

        <img
          className="auth-illustration-image"
          src={mode === 'login' ? twiggyIllustration : twiggyRestaurantIllustration}
          alt={mode === 'login'
            ? 'Illustration of a Twiggy Genie chef preparing a meal in the kitchen'
            : 'Illustration of a chef welcoming diners and presenting a meal'}
        />

        <p className="auth-art-footer">
          {mode === 'login'
            ? 'Fresh finds · thoughtful bites · a little magic'
            : 'Good company · generous plates · come as you are'}
        </p>
      </section>

      <main className="auth-form-panel">
        <div className="auth-card">
          <header className="auth-card-header">
            <p className="auth-eyebrow">
              {mode === 'login' ? 'Welcome back' : 'Join Twiggy Genie'}
            </p>
            <h1>
              {mode === 'login'
                ? 'Good food is waiting.'
                : 'Create your food space.'}
            </h1>
            <p className="auth-description">
              {mode === 'login'
                ? 'Sign in to continue discovering and ordering.'
                : 'Create your account and let us find your kind of meal.'}
            </p>
          </header>

          <form onSubmit={handleSubmit}>
            {mode === 'register' && (
              <label className="auth-field">
                <span>Your name</span>
                <div className="auth-input">
                  <User size={18} aria-hidden="true" />
                  <input
                    type="text"
                    value={name}
                    onChange={e => setName(e.target.value)}
                    placeholder="Your name"
                    autoComplete="name"
                    required
                  />
                </div>
              </label>
            )}

            <label className="auth-field">
              <span>Email address</span>
              <div className="auth-input">
                <Mail size={18} aria-hidden="true" />
                <input
                  type="email"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  autoComplete="username"
                  required
                />
              </div>
            </label>

            <label className="auth-field">
              <span>Password</span>
              <div className="auth-input">
                <Lock size={18} aria-hidden="true" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder={mode === 'register' ? 'At least 8 characters' : 'Enter your password'}
                  minLength={mode === 'register' ? 8 : undefined}
                  autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                  required
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  title={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword
                    ? <EyeOff size={18} />
                    : <Eye size={18} />}
                </button>
              </div>
            </label>

            {success && (
              <div className="auth-success" role="status">
                {success}
              </div>
            )}

            {error && (
              <div className="auth-error" role="alert">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="auth-submit"
              disabled={loading}
            >
              {loading
                ? 'Please wait...'
                : mode === 'login'
                  ? 'Sign in'
                  : 'Sign up'}
            </button>
          </form>

          <div className="auth-switch">
            <span>
              {mode === 'login'
                ? "New to Twiggy?"
                : 'Already have an account?'}
            </span>
            <button type="button" onClick={switchMode}>
              {mode === 'login' ? 'Create an account' : 'Sign in'}
            </button>
          </div>

          <p className="auth-footer">
            <Leaf size={13} aria-hidden="true" />
            A little magic, made for your table.
          </p>
        </div>
      </main>
    </div>
  )
}
