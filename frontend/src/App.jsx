
import { useCallback, useEffect, useRef, useState } from 'react'

import {
  Plus, MessageSquare, Search, Settings, Menu,
  Paperclip, Sparkles, Leaf, User,
  PanelLeftClose, ArrowUp, LogOut,
  LoaderCircle, Trash2
} from 'lucide-react'

import Auth from './Auth'
import { api } from './api'
import './App.css'

function App() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(true)

  const [message, setMessage] = useState('')
  const [messages, setMessages] = useState([])
  const [conversations, setConversations] = useState([])
  const [conversationId, setConversationId] = useState(null)

  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [loading, setLoading] = useState(false)
  const [historyLoading, setHistoryLoading] = useState(false)
  const [error, setError] = useState('')

  const conversationIdRef = useRef(null)
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)

  // RESTORE LOGIN
  useEffect(() => {
    async function restoreSession() {
      const token = sessionStorage.getItem('twiggy_token')

      if (token) {
        try {
          const profile = await api.me()
          setUser(profile)
        } catch {
          sessionStorage.removeItem('twiggy_token')
        }
      }

      setChecking(false)
    }

    restoreSession()
  }, [])

  // LOAD CONVERSATIONS
  const loadConversations = useCallback(async () => {
    if (!user?.id) return

    try {
      const data = await api.conversations(user.id)
      setConversations(data)
    } catch (err) {
      setError(err.message)
    }
  }, [user])

  useEffect(() => {
    if (user) {
      loadConversations()
    }
  }, [user, loadConversations])

  // AUTOMATIC SCROLL
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: 'smooth',
      block: 'end'
    })
  }, [messages, loading])

  // LOAD OLD MESSAGES
  async function selectConversation(conversation) {
    conversationIdRef.current = conversation.id

    setConversationId(conversation.id)
    setMessages([])
    setMessage('')
    setError('')
    setHistoryLoading(true)

    try {
      const data = await api.messages(conversation.id)

      if (conversationIdRef.current !== conversation.id) return

      setMessages(
        data
          .filter(item =>
            item.role === 'user' ||
            item.role === 'assistant'
          )
          .map(item => ({
            id: item.id,
            text: item.content,
            sender: item.role,
          }))
      )

    } catch (err) {
      if (conversationIdRef.current === conversation.id) {
        setError(err.message)
      }
    } finally {
      if (conversationIdRef.current === conversation.id) {
        setHistoryLoading(false)
      }
    }
  }

  // NEW CHAT
  function startNewChat() {
    conversationIdRef.current = null

    setConversationId(null)
    setMessages([])
    setMessage('')
    setError('')
    setHistoryLoading(false)
  }

  // SEND MESSAGE WITH STREAMING
  async function sendMessage(e) {
    e.preventDefault()

    const text = message.trim()

    if (
      !text ||
      loading ||
      historyLoading ||
      !user
    ) return

    setMessage('')
    setError('')
    setLoading(true)

    let activeId = conversationIdRef.current

    const temporaryUserId = `user-${Date.now()}`
    const temporaryAssistantId = `assistant-${Date.now()}`

    try {
      // CREATE CONVERSATION IF NEW
      if (!activeId) {
        const conversation = await api.createConversation(
          user.id,
          text.slice(0, 60)
        )

        activeId = conversation.id

        conversationIdRef.current = activeId
        setConversationId(activeId)

        loadConversations()
      }

      // DISPLAY USER MESSAGE
      if (conversationIdRef.current === activeId) {
        setMessages(previous => [
          ...previous,
          {
            id: temporaryUserId,
            text,
            sender: 'user'
          },
          {
            id: temporaryAssistantId,
            text: '',
            sender: 'assistant',
            streaming: true
          }
        ])
      }

      // STREAM RESPONSE FROM TWIGGY
      let completeResponse = ''

      await api.streamChat(
        activeId,
        text,
        (chunk) => {
          completeResponse += chunk

          if (conversationIdRef.current === activeId) {
            setMessages(previous =>
              previous.map(item =>
                item.id === temporaryAssistantId
                  ? {
                      ...item,
                      text: completeResponse,
                      streaming: true
                    }
                  : item
              )
            )
          }
        }
      )

      if (!completeResponse.trim()) {
        throw new Error(
          'Twiggy returned an empty response. Please try again.'
        )
      }

      // FINISH STREAMING
      if (conversationIdRef.current === activeId) {
        setMessages(previous =>
          previous.map(item => {
            if (item.id === temporaryUserId) {
              return {
                ...item,
                id: `user-${Date.now()}`
              }
            }

            if (item.id === temporaryAssistantId) {
              return {
                ...item,
                text: completeResponse,
                streaming: false
              }
            }

            return item
          })
        )
      }

      // REFRESH CONVERSATION HISTORY
      loadConversations()

    } catch (err) {
      if (conversationIdRef.current === activeId) {
        setError(
          err.message || 'Unable to send your message.'
        )

        // Remove unfinished assistant response
        setMessages(previous =>
          previous.filter(
            item => item.id !== temporaryAssistantId
          )
        )
      }
    } finally {
      setLoading(false)
    }
  }

  // DELETE CONVERSATION
  async function deleteConversation(e, id) {
    e.stopPropagation()

    if (!window.confirm('Delete this conversation?')) return

    try {
      await api.deleteConversation(id)

      setConversations(previous =>
        previous.filter(item => item.id !== id)
      )

      if (conversationIdRef.current === id) {
        startNewChat()
      }

    } catch (err) {
      setError(err.message)
    }
  }

  // LOGOUT
  function logout() {
    sessionStorage.removeItem('twiggy_token')

    conversationIdRef.current = null

    setUser(null)
    setMessages([])
    setConversations([])
    setConversationId(null)
    setMessage('')
    setError('')
  }

  // SUGGESTIONS
  const suggestions = [
    {
      title: 'Help me plan',
      text: 'Organise my day and priorities'
    },
    {
      title: 'Write something',
      text: 'Create emails, notes and ideas'
    },
    {
      title: 'Learn something',
      text: 'Explain a topic in simple words'
    },
    {
      title: 'Explore ideas',
      text: 'Brainstorm something creative'
    }
  ]

  // LOADING SCREEN
  if (checking) {
    return <div className="auth-screen">Preparing Twiggy...</div>
  }

  // LOGIN SCREEN
  if (!user) {
    return <Auth onAuthenticated={setUser} />
  }

  return (
    <div className="app-shell">

      {/* SIDEBAR */}
      {sidebarOpen && (
        <aside className="sidebar">

          <div className="brand">
            <div className="brand-icon">
              <Leaf size={23} />
            </div>

            <div>
              <span className="brand-name">twiggy</span>
              <span className="brand-subtitle">
                YOUR PERSONAL GENIE
              </span>
            </div>

            <button
              className="icon-button close-sidebar"
              onClick={() => setSidebarOpen(false)}
            >
              <PanelLeftClose size={19} />
            </button>
          </div>

          <button
            className="new-chat-button"
            onClick={startNewChat}
          >
            <Plus size={18} />
            <span>New chat</span>
          </button>

          <div className="sidebar-search">
            <Search size={17} />
            <span>Your conversations</span>
          </div>

          <div className="sidebar-section">
            <p className="section-label">YOUR WORKSPACE</p>

            <button className="sidebar-link active">
              <MessageSquare size={17} />
              <span>Conversations</span>
            </button>
          </div>

          {/* CHAT HISTORY */}
          <div className="history-section">
            <p className="section-label">RECENT</p>

            {conversations.map(item => (
              <div className="history-row" key={item.id}>

                <button
                  className={`history-item ${
                    conversationId === item.id ? 'selected' : ''
                  }`}
                  onClick={() => selectConversation(item)}
                >
                  <MessageSquare size={15} />

                  <span>
                    {item.title || 'New conversation'}
                  </span>
                </button>

                <button
                  className="history-delete"
                  title="Delete conversation"
                  onClick={e => deleteConversation(e, item.id)}
                >
                  <Trash2 size={14} />
                </button>

              </div>
            ))}

            {conversations.length === 0 && (
              <p className="empty-history">
                Your conversations will appear here.
              </p>
            )}
          </div>

          {/* SIDEBAR BOTTOM */}
          <div className="sidebar-bottom">

            <button className="sidebar-link">
              <Settings size={18} />
              <span>Settings</span>
            </button>

            <div className="profile-card">

              <div className="avatar">
                <User size={18} />
              </div>

              <div className="profile-info">
                <span className="profile-name">
                  {user.display_name || user.email}
                </span>

                <span className="profile-status">
                  Personal workspace
                </span>
              </div>

              <button
                className="icon-button"
                title="Log out"
                onClick={logout}
              >
                <LogOut size={17} />
              </button>

            </div>
          </div>

        </aside>
      )}

      {/* MAIN AREA */}
      <main className="main-area">

        <header className="topbar">

          <div className="topbar-left">

            {!sidebarOpen && (
              <button
                className="icon-button"
                onClick={() => setSidebarOpen(true)}
              >
                <Menu size={20} />
              </button>
            )}

            <span className="breadcrumb">Workspace</span>
            <span className="breadcrumb-divider">/</span>

            <span className="breadcrumb-current">
              Conversation
            </span>

          </div>

          <div className="topbar-right">

            <div className="online-indicator"></div>

            <span className="online-text">
              {historyLoading
                ? 'Loading conversation...'
                : loading
                  ? 'Twiggy is responding...'
                  : 'Genie is ready'}
            </span>

          </div>

        </header>

        {/* CHAT CONTAINER */}
        <div className="chat-container">

          {historyLoading ? (

            <div className="welcome-screen">
              <LoaderCircle
                size={28}
                className="loading-icon"
              />
              <p>Loading your conversation...</p>
            </div>

          ) : messages.length === 0 ? (

            /* WELCOME SCREEN */
            <div className="welcome-screen">

              <div className="welcome-symbol">
                <div className="symbol-glow"></div>

                <Leaf size={37} strokeWidth={1.4} />

                <Sparkles
                  className="symbol-sparkle"
                  size={18}
                />
              </div>

              <p className="welcome-eyebrow">
                A LITTLE MAGIC, A LOT OF POSSIBILITY
              </p>

              <h1>
                Hello, {user.display_name || 'there'}
                <span className="heading-period">.</span>
                <br />

                <span className="heading-gradient">
                  What shall we create?
                </span>
              </h1>

              <p className="welcome-description">
                I'm Twiggy, your personal AI companion.
                <br className="desktop-break" />
                Think of something. I'll help you make it happen.
              </p>

              <div className="suggestion-grid">

                {suggestions.map((item, index) => (
                  <button
                    className="suggestion-card"
                    key={index}
                    onClick={() => {
                      setMessage(item.title + ': ')
                      textareaRef.current?.focus()
                    }}
                  >
                    <span className="suggestion-icon">?</span>

                    <span className="suggestion-title">
                      {item.title}
                    </span>

                    <span className="suggestion-text">
                      {item.text}
                    </span>
                  </button>
                ))}

              </div>
            </div>

          ) : (

            /* CHAT MESSAGES */
            <div className="messages-area">

              {messages.map(item => (
                <div
                  className={`message-row ${
                    item.sender === 'user'
                      ? 'user-message-row'
                      : 'assistant-message-row'
                  }`}
                  key={item.id}
                >

                  <div
                    className={`message-avatar ${
                      item.sender === 'user'
                        ? 'user-avatar'
                        : 'genie-avatar'
                    }`}
                  >
                    {item.sender === 'user'
                      ? <User size={17} />
                      : <Leaf size={17} />}
                  </div>

                  <div className="message-content">

                    <span className="message-author">
                      {item.sender === 'user'
                        ? 'You'
                        : 'Twiggy'}
                    </span>

                    <p>
                      {item.text}

                      {item.streaming && (
                        <span className="streaming-cursor">▍</span>
                      )}
                    </p>

                  </div>

                </div>
              ))}

              {/* THINKING INDICATOR */}
              {loading && messages.every(
                item => !item.streaming
              ) && (
                <div className="message-row assistant-message-row">

                  <div className="message-avatar genie-avatar">
                    <Leaf size={17} />
                  </div>

                  <div className="message-content">

                    <span className="message-author">
                      Twiggy
                    </span>

                    <p className="thinking-text">
                      <LoaderCircle
                        size={17}
                        className="loading-icon"
                      />
                      Thinking...
                    </p>

                  </div>

                </div>
              )}

              <div ref={messagesEndRef} />

            </div>
          )}

          {/* ERROR */}
          {error && (
            <div className="chat-error">
              {error}
            </div>
          )}

          {/* MESSAGE COMPOSER */}
          <div className="composer-wrapper">

            <form
              className="message-composer"
              onSubmit={sendMessage}
            >

              <textarea
                ref={textareaRef}
                value={message}
                onChange={e => setMessage(e.target.value)}
                onKeyDown={e => {
                  if (
                    e.key === 'Enter' &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault()

                    if (
                      message.trim() &&
                      !loading &&
                      !historyLoading
                    ) {
                      e.currentTarget.form.requestSubmit()
                    }
                  }
                }}
                placeholder="Message Twiggy..."
                rows={1}
                disabled={loading || historyLoading}
              />

              <div className="composer-bottom">

                <div className="composer-tools">

                  <button
                    type="button"
                    className="composer-tool"
                    title="Attachments"
                    disabled
                  >
                    <Paperclip size={18} />
                  </button>

                  <span className="composer-hint">
                    Your ideas are safe with Twiggy.
                  </span>

                </div>

                <button
                  type="submit"
                  className="send-button"
                  disabled={
                    !message.trim() ||
                    loading ||
                    historyLoading
                  }
                  aria-label="Send message"
                >
                  <ArrowUp size={19} />
                </button>

              </div>

            </form>

            <p className="disclaimer">
              Twiggy can make mistakes. Always check important information.
            </p>

          </div>

        </div>
      </main>
    </div>
  )
}

export default App
