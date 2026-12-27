
import { useCallback, useEffect, useRef, useState } from 'react'

import {
  Plus, MessageSquare, Search, Settings, Menu,
  Paperclip, Sparkles, Leaf, User,
  PanelLeftClose, ArrowUp, LogOut,
  LoaderCircle, Trash2, ShoppingBasket, RefreshCw, X
} from 'lucide-react'

import Auth from './Auth'
import { api } from './api'
import './App.css'

const TOOL_ACTIVITY_LABELS = new Map([
  ['Searching restaurant options...', 'Searching restaurants'],
  ['Checking the restaurant menu...', 'Fetching menu'],
  ['Updating your cart...', 'Updating cart'],
  ['Checking your cart...', 'Viewing cart'],
  ['Preparing an order preview...', 'Previewing order'],
  ['Checking your order status...', 'Tracking order'],
  ['Checking cancellation eligibility...', 'Checking cancellation'],
  ['Processing the order you confirmed...', 'Placing order'],
])

function renderAssistantText(text) {
  const activityMessages = [...TOOL_ACTIVITY_LABELS.keys()]
  const activityPattern = new RegExp(
    `(${activityMessages.map(value =>
      value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    ).join('|')})`,
    'g'
  )

  return text.split(activityPattern).map((part, index) => {
    const label = TOOL_ACTIVITY_LABELS.get(part)
    return label
      ? <span className="tool-activity" key={`${part}-${index}`}>{label}</span>
      : part
  })
}

function parseOrderPreview(text) {
  const match = /Order preview:\r?\n([\s\S]*?)Reply [“"]yes, place the order[”"] to confirm\./.exec(text)
  if (!match) return null

  const lines = match[1].split(/\r?\n/)
  const items = lines.flatMap(line => {
    const item = /^-\s*(\d+)\s+×\s+(.+):\s*₹([\d,]+)$/.exec(line.trim())
    return item
      ? [{ quantity: item[1], name: item[2], subtotal: item[3] }]
      : []
  })
  const deliveryFee = /^Delivery fee:\s*₹([\d,]+)$/.exec(
    lines.find(line => line.startsWith('Delivery fee:')) || ''
  )?.[1]
  const total = /^Exact total:\s*₹([\d,]+)$/.exec(
    lines.find(line => line.startsWith('Exact total:')) || ''
  )?.[1]
  const eta = /^Estimated delivery:\s*(.+)$/.exec(
    lines.find(line => line.startsWith('Estimated delivery:')) || ''
  )?.[1]
  const address = /^Delivery address:\s*(.+)$/.exec(
    lines.find(line => line.startsWith('Delivery address:')) || ''
  )?.[1]

  if (!items.length || !total) return null

  return {
    before: text.slice(0, match.index),
    after: text.slice(match.index + match[0].length),
    items,
    deliveryFee,
    total,
    eta,
    address,
  }
}

function parseAdditionalConfirmation(text) {
  const match = /Orders above ₹2,000 need an additional confirmation\.\s*The exact total is ₹([\d,]+)\./.exec(text)
  return match ? { total: match[1] } : null
}

function formatRupees(value) {
  const amount = Number(
    typeof value === 'string' ? value.replace(/,/g, '') : value
  )
  return Number.isFinite(amount)
    ? `₹${amount.toLocaleString('en-IN')}`
    : '₹—'
}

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
  const [cart, setCart] = useState({ items: [], total: 0 })
  const [cartLoading, setCartLoading] = useState(false)
  const [cartError, setCartError] = useState('')
  const [cartOpen, setCartOpen] = useState(false)

  const conversationIdRef = useRef(null)
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)
  const cartRequestRef = useRef(0)
  const messageSequenceRef = useRef(0)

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

  const loadCart = useCallback(async () => {
    if (!user) return

    const requestId = ++cartRequestRef.current
    setCartLoading(true)
    setCartError('')
    try {
      const nextCart = await api.cart()
      if (cartRequestRef.current === requestId) {
        setCart(nextCart)
      }
    } catch (err) {
      if (cartRequestRef.current === requestId) {
        setCartError(err.message || 'Unable to load your cart.')
      }
    } finally {
      if (cartRequestRef.current === requestId) {
        setCartLoading(false)
      }
    }
  }, [user])

  useEffect(() => {
    if (!user) return undefined

    const timer = window.setTimeout(() => {
      void loadConversations()
      void loadCart()
    }, 0)

    return () => window.clearTimeout(timer)
  }, [user, loadConversations, loadCart])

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

  async function submitMessage(value) {
    const text = value.trim()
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

    const messageSequence = ++messageSequenceRef.current
    const temporaryUserId = `user-${messageSequence}`
    const temporaryAssistantId = `assistant-${messageSequence}`
    let completeResponse = ''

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
              return item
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
          completeResponse.trim()
            ? 'The connection was interrupted. The partial response is shown; try again if needed.'
            : err.message || 'Unable to send your message.'
        )

        setMessages(previous => {
          if (!completeResponse.trim()) {
            return previous.filter(
              item => item.id !== temporaryAssistantId
            )
          }

          return previous.map(item =>
            item.id === temporaryAssistantId
              ? {
                  ...item,
                  text: `${completeResponse}\n\nConnection interrupted.`,
                  streaming: false,
                }
              : item
          )
        })
      }
    } finally {
      if (
        sessionStorage.getItem('twiggy_token') &&
        /Updating your cart\.\.\.|Checking your cart\.\.\.|Processing the order you confirmed\.\.\.|Your order was placed\./.test(
          completeResponse
        )
      ) {
        await loadCart()
      }
      setLoading(false)
    }
  }

  // SEND MESSAGE WITH STREAMING
  function sendMessage(e) {
    e.preventDefault()
    return submitMessage(message)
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
    cartRequestRef.current += 1

    conversationIdRef.current = null

    setUser(null)
    setMessages([])
    setConversations([])
    setConversationId(null)
    setMessage('')
    setError('')
    setCart({ items: [], total: 0 })
    setCartError('')
    setCartOpen(false)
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
  const cartItemCount = cart.items.reduce(
    (count, item) => count + item.quantity,
    0
  )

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

            <button
              type="button"
              className="cart-toggle"
              onClick={() => setCartOpen(open => !open)}
              aria-label={`Open cart, ${cartItemCount} items`}
            >
              <ShoppingBasket size={18} />
              <span>Cart</span>
              <span className="cart-count">{cartItemCount}</span>
            </button>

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

              {messages.map((item, index) => {
                const preview = item.sender === 'assistant'
                  ? parseOrderPreview(item.text)
                  : null
                const additionalConfirmation = item.sender === 'assistant'
                  ? parseAdditionalConfirmation(item.text)
                  : null
                const canConfirm = (
                  index === messages.length - 1 &&
                  !item.streaming &&
                  !loading &&
                  !historyLoading
                )
                const toolFailure = (
                  /I (?:could not|cannot) (?:access|place|verify)|operation could not be completed/i
                    .test(item.text)
                )

                return (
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

                      {preview ? (
                        <>
                          {preview.before && (
                            <p>{renderAssistantText(preview.before)}</p>
                          )}
                          <section className="order-preview-card" aria-label="Order preview">
                            <h3>Order preview</h3>
                            <ul>
                              {preview.items.map((orderItem, itemIndex) => (
                                <li key={`${orderItem.name}-${itemIndex}`}>
                                  <span>
                                    {orderItem.quantity} × {orderItem.name}
                                  </span>
                                  <strong>{formatRupees(orderItem.subtotal)}</strong>
                                </li>
                              ))}
                            </ul>
                            <div className="preview-total-row">
                              <span>Delivery fee</span>
                              <span>
                                {preview.deliveryFee === undefined
                                  ? 'Not itemized'
                                  : formatRupees(preview.deliveryFee)}
                              </span>
                            </div>
                            <div className="preview-total-row final-total">
                              <span>Final total</span>
                              <strong>{formatRupees(preview.total)}</strong>
                            </div>
                            {preview.eta && (
                              <p className="preview-detail">
                                Estimated delivery: {preview.eta}
                              </p>
                            )}
                            {preview.address && (
                              <p className="preview-detail">
                                Delivering to: {preview.address}
                              </p>
                            )}
                          </section>
                          {preview.after && (
                            <p>{renderAssistantText(preview.after)}</p>
                          )}
                          {item.streaming && (
                            <span className="streaming-cursor">▍</span>
                          )}
                          {canConfirm && (
                            <button
                              type="button"
                              className="order-confirm-button"
                              onClick={() => submitMessage('Yes, place the order.')}
                            >
                              Confirm this order · {formatRupees(preview.total)}
                            </button>
                          )}
                        </>
                      ) : (
                        <p className={toolFailure ? 'tool-failure' : ''}>
                          {item.sender === 'assistant'
                            ? renderAssistantText(item.text)
                            : item.text}

                          {item.streaming && (
                            <span className="streaming-cursor">▍</span>
                          )}
                        </p>
                      )}

                      {!preview && additionalConfirmation && canConfirm && (
                        <div className="additional-confirmation">
                          <span>
                            Additional confirmation required for orders above ₹2,000.
                          </span>
                          <button
                            type="button"
                            className="order-confirm-button"
                            onClick={() => submitMessage('Yes.')}
                          >
                            Confirm {formatRupees(additionalConfirmation.total)}
                          </button>
                        </div>
                      )}

                    </div>

                  </div>
                )
              })}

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

      {cartOpen && (
        <button
          type="button"
          className="cart-backdrop"
          aria-label="Close cart panel"
          onClick={() => setCartOpen(false)}
        />
      )}

      <aside
        className={`cart-panel ${cartOpen ? 'cart-panel-open' : ''}`}
        aria-label="Your cart"
      >
        <div className="cart-panel-header">
          <div>
            <h2>Your cart</h2>
            <span>{cartItemCount} {cartItemCount === 1 ? 'item' : 'items'}</span>
          </div>
          <div className="cart-panel-actions">
            <button
              type="button"
              className="icon-button"
              title="Refresh cart"
              aria-label="Refresh cart"
              onClick={loadCart}
              disabled={cartLoading}
            >
              <RefreshCw size={16} className={cartLoading ? 'loading-icon' : ''} />
            </button>
            <button
              type="button"
              className="icon-button cart-close"
              title="Close cart"
              aria-label="Close cart"
              onClick={() => setCartOpen(false)}
            >
              <X size={18} />
            </button>
          </div>
        </div>

        <div className="cart-panel-body">
          {cartLoading && cart.items.length === 0 ? (
            <p className="cart-state">
              <LoaderCircle size={17} className="loading-icon" />
              Loading your cart...
            </p>
          ) : cartError ? (
            <div className="cart-error">
              <p>{cartError}</p>
              <button type="button" onClick={loadCart}>Try again</button>
            </div>
          ) : cart.items.length === 0 ? (
            <p className="cart-state">Your cart is empty. Ask Twiggy to find something delicious.</p>
          ) : (
            cart.items.map((item, index) => (
              <article className="cart-item" key={`${item.dish.id}-${index}`}>
                <span className="cart-restaurant">{item.restaurant_name}</span>
                <div className="cart-item-heading">
                  <strong>{item.dish.name}</strong>
                  <span>{formatRupees(item.dish.price)}</span>
                </div>
                <div className="cart-item-totals">
                  <span>Qty {item.quantity}</span>
                  <strong>Subtotal {formatRupees(item.line_total)}</strong>
                </div>
              </article>
            ))
          )}
        </div>

        <div className="cart-panel-footer">
          <div className="cart-grand-total">
            <span>Server total</span>
            <strong>{formatRupees(cart.total)}</strong>
          </div>
          <p>Prices and totals are provided by Twiggy.</p>
        </div>
      </aside>
    </div>
  )
}

export default App
