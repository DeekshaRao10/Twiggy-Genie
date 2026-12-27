
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'

import {
  Plus, MessageSquare, Search, Settings, Menu,
  Sparkles, Leaf, User,
  PanelLeftClose, ArrowUp, LogOut,
  LoaderCircle, Trash2, ShoppingBasket,
  RefreshCw, X, Copy, Pencil, Check,
  Mic, MicOff, Volume2, VolumeX,
  Store, Package, Minus
} from 'lucide-react'

import Auth from './Auth'
import { api } from './api'
import ProfileSettingsModal from './components/ProfileSettingsModal'
import RestaurantsView from './components/RestaurantsView'
import OrdersView from './components/OrdersView'
import restaurantIllustration from './assets/twiggy-restaurant-illustration.svg'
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

const ACTIVITY_PATTERN = new RegExp(
  `(${[...TOOL_ACTIVITY_LABELS.keys()].map(value =>
    value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  ).join('|')})`,
  'g'
)

const SUGGESTIONS = [
  {
    icon: Search,
    title: 'Find restaurants',
    text: 'Browse options around your city',
    prompt: 'Find restaurants in my city',
  },
  {
    icon: Leaf,
    title: 'Find a meal',
    text: 'Get ideas that match your preferences',
    prompt: 'Help me find a meal that matches my preferences',
  },
  {
    icon: MessageSquare,
    title: 'Explore a menu',
    text: 'See dishes and their details',
    prompt: 'Show me restaurant menus',
  },
  {
    icon: ShoppingBasket,
    title: 'Check my cart',
    text: 'Review items and the current total',
    prompt: 'Show my cart',
  },
]

function renderAssistantText(text) {
  return text.split(ACTIVITY_PATTERN).map((part, index) => {
    const label = TOOL_ACTIVITY_LABELS.get(part)

    return label
      ? <span className="tool-activity" key={`${part}-${index}`}>{label}</span>
      : part
  })
}

const MessageRow = memo(function MessageRow({
  item,
  index,
  isLast,
  isSpeaking,
  actionsDisabled,
  onCopy,
  onToggleSpeech,
  onStartEdit,
  onRegenerate,
  onConfirmOrder,
}) {
  const preview = useMemo(
    () => (item.sender === 'assistant' ? parseOrderPreview(item.text) : null),
    [item.sender, item.text]
  )

  const additionalConfirmation = useMemo(
    () => (item.sender === 'assistant' ? parseAdditionalConfirmation(item.text) : null),
    [item.sender, item.text]
  )

  const canConfirm = isLast && !item.streaming && !actionsDisabled

  const toolFailure =
    /I (?:could not|cannot) (?:access|place|verify)|operation could not be completed/i
      .test(item.text)

  return (
    <div
      className={`message-row ${
        item.sender === 'user'
          ? 'user-message-row'
          : 'assistant-message-row'
      }`}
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

            <section
              className="order-preview-card"
              aria-label="Order preview"
            >
              <h3>Order preview</h3>

              <ul>
                {preview.items.map((orderItem, itemIndex) => (
                  <li key={`${orderItem.name}-${itemIndex}`}>
                    <span>
                      {orderItem.quantity} × {orderItem.name}
                    </span>

                    <strong>
                      {formatRupees(orderItem.subtotal)}
                    </strong>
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
                onClick={() => onConfirmOrder('Yes, place the order.')}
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
              onClick={() => onConfirmOrder('Yes.')}
            >
              Confirm {formatRupees(additionalConfirmation.total)}
            </button>

          </div>
        )}

        {/* MESSAGE ACTIONS */}
        {!item.streaming && (
          <div className="message-actions">

            <button
              type="button"
              className="message-action-button"
              title="Copy message"
              aria-label="Copy message"
              onClick={() => onCopy(item.text)}
            >
              <Copy size={14} />
            </button>

            {item.sender === 'assistant' &&
              item.text.trim() && (
                <button
                  type="button"
                  className={`message-action-button speaker-button ${
                    isSpeaking
                      ? 'speaker-button-active'
                      : ''
                  }`}
                  title={
                    isSpeaking
                      ? 'Stop reading response'
                      : 'Read response aloud'
                  }
                  aria-label={
                    isSpeaking
                      ? 'Stop reading response'
                      : 'Read response aloud'
                  }
                  aria-pressed={isSpeaking}
                  onClick={() => onToggleSpeech(item)}
                >
                  {isSpeaking
                    ? <VolumeX size={14} />
                    : <Volume2 size={14} />}
                </button>
              )}

            {item.sender === 'user' && (
              <button
                type="button"
                className="message-action-button"
                title="Edit message"
                aria-label="Edit message"
                disabled={actionsDisabled}
                onClick={() => onStartEdit(item)}
              >
                <Pencil size={14} />
              </button>
            )}

            {item.sender === 'assistant' &&
              isLast && (
                <button
                  type="button"
                  className="message-action-button"
                  title="Regenerate response"
                  aria-label="Regenerate response"
                  disabled={actionsDisabled}
                  onClick={() => onRegenerate(index)}
                >
                  <RefreshCw size={14} />
                </button>
              )}

          </div>
        )}

      </div>

    </div>
  )
})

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

function selectedConversationKey(userId) {
  return `twiggy_selected_conversation:${userId}`
}

function workspaceViewKey(userId) {
  return `twiggy_workspace_view:${userId}`
}

function appSettingsKey(userId) {
  return `twiggy_app_settings:${userId}`
}

const DEFAULT_APP_SETTINGS = {
  theme: 'light',
  voiceInputEnabled: true,
  autoSpeakResponses: false,
}

function loadUserAppSettings(userId) {
  if (!userId) return { ...DEFAULT_APP_SETTINGS }
  try {
    const raw = localStorage.getItem(appSettingsKey(userId))
    if (!raw) return { ...DEFAULT_APP_SETTINGS }
    const parsed = JSON.parse(raw)
    return {
      theme: parsed.theme === 'dark' ? 'dark' : 'light',
      voiceInputEnabled: parsed.voiceInputEnabled !== false,
      autoSpeakResponses: Boolean(parsed.autoSpeakResponses),
    }
  } catch {
    return { ...DEFAULT_APP_SETTINGS }
  }
}

function normalizeMessages(data) {
  return data
    .filter(item => item.role === 'user' || item.role === 'assistant')
    .map(item => ({
      id: item.id,
      text: item.content,
      sender: item.role,
    }))
}

function App() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(true)

  const [message, setMessage] = useState('')
  const [messagesByConversation, setMessagesByConversation] = useState({})
  const [conversations, setConversations] = useState([])
  const [conversationId, setConversationId] = useState(null)
  const [currentDraftKeyState, setCurrentDraftKeyState] = useState('new:0')

  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [activeRequest, setActiveRequest] = useState(null)
  const [historyLoading, setHistoryLoading] = useState(false)
  const [error, setError] = useState('')
  const [conversationErrors, setConversationErrors] = useState({})
  const [cart, setCart] = useState({ items: [], total: 0 })
  const [cartLoading, setCartLoading] = useState(false)
  const [cartError, setCartError] = useState('')
  const [cartOpen, setCartOpen] = useState(false)

  // Message editing and copy feedback
  const [editingMessageId, setEditingMessageId] = useState(null)
  const [editDraft, setEditDraft] = useState('')
  const [messageNotice, setMessageNotice] = useState('')

  // Voice input
  const [isListening, setIsListening] = useState(false)
  const [voiceError, setVoiceError] = useState('')
  const [speakingMessageId, setSpeakingMessageId] = useState(null)

  // Workspace views, profile/settings modal, and interactive cart checkout
  const [workspaceView, setWorkspaceView] = useState('conversations')
  const [modalTab, setModalTab] = useState(null)
  const [appSettings, setAppSettings] = useState(() => ({ ...DEFAULT_APP_SETTINGS }))
  const [cartActionLoadingId, setCartActionLoadingId] = useState(null)
  const [cartPreview, setCartPreview] = useState(null)
  const [cartPreviewLoading, setCartPreviewLoading] = useState(false)
  const [stage1Status, setStage1Status] = useState('idle')
  const [stage2Status, setStage2Status] = useState('idle')
  const [stage2Loading, setStage2Loading] = useState(false)
  const [stage2Message, setStage2Message] = useState('')
  const [cartAdditionalConfirmed, setCartAdditionalConfirmed] = useState(false)
  const [placingCartOrder, setPlacingCartOrder] = useState(false)
  const [cartCheckoutError, setCartCheckoutError] = useState('')
  const [lastPlacedOrder, setLastPlacedOrder] = useState(null)
  const [highlightedOrderId, setHighlightedOrderId] = useState(null)

  const conversationIdRef = useRef(null)
  const selectionSequenceRef = useRef(0)
  const historySequenceRef = useRef(0)
  const historySequenceByConversationRef = useRef(new Map())
  const conversationsRequestRef = useRef(0)
  const requestInFlightRef = useRef(null)
  const sessionSequenceRef = useRef(0)
  const selectConversationRef = useRef(null)
  const draftsRef = useRef({})
  const draftSequenceRef = useRef(0)
  const currentDraftKeyRef = useRef('new:0')
  const conversationRestoreUserRef = useRef(null)
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)
  const cartRequestRef = useRef(0)
  const messageSequenceRef = useRef(0)
  const streamingRenderFrameRef = useRef(null)

  // Voice recognition references
  const recognitionRef = useRef(null)
  const voiceActiveRef = useRef(false)
  const voiceBaseDraftRef = useRef('')
  const voiceDraftKeyRef = useRef('')
  const voiceFinalTranscriptRef = useRef('')
  const voiceSessionSequenceRef = useRef(0)
  const speechUtteranceRef = useRef(null)

  const messages = useMemo(
    () => conversationId
      ? messagesByConversation[conversationId] || []
      : [],
    [conversationId, messagesByConversation]
  )

  const loading = Boolean(
    activeRequest &&
    (activeRequest.conversationId
      ? activeRequest.conversationId === conversationId
      : conversationId === null &&
        activeRequest.draftKey === currentDraftKeyState)
  )

  function currentDraftKey() {
    return conversationIdRef.current
      ? `conversation:${conversationIdRef.current}`
      : currentDraftKeyRef.current
  }

  function updateDraft(value) {
    const draftKey = currentDraftKey()
    draftsRef.current[draftKey] = value
    setMessage(value)

    // Keep active voice dictation anchored to manual edits so subsequent
    // speech events append instead of overwriting or restoring deleted text.
    if (voiceActiveRef.current && voiceDraftKeyRef.current === draftKey) {
      voiceBaseDraftRef.current = value
      voiceFinalTranscriptRef.current = ''
    }
  }

  // Update the draft that started recording.
  function updateVoiceDraft(value) {
    const draftKey = voiceDraftKeyRef.current

    if (!draftKey || !voiceActiveRef.current) return

    draftsRef.current[draftKey] = value

    if (currentDraftKey() === draftKey) {
      setMessage(value)
    }
  }

  // Prepare assistant text for natural text-to-speech playback.
  function formatSpeechText(text) {
    let cleaned = text
    for (const activityText of TOOL_ACTIVITY_LABELS.keys()) {
      cleaned = cleaned.split(activityText).join(' ')
    }
    return cleaned.replace(/\s+/g, ' ').trim()
  }

  // Stop any speech currently being played by the page.
  function stopSpeechPlayback() {
    speechUtteranceRef.current = null

    if (typeof window.speechSynthesis?.cancel === 'function') {
      window.speechSynthesis.cancel()
    }

    setSpeakingMessageId(null)
  }

  // Read an assistant response aloud, or stop it if it is already speaking.
  function toggleSpeechPlayback(item) {
    if (speechUtteranceRef.current?.messageId === item.id) {
      stopSpeechPlayback()
      return
    }

    const synthesis = window.speechSynthesis
    const SpeechSynthesisUtterance = window.SpeechSynthesisUtterance

    if (
      !synthesis ||
      typeof synthesis.speak !== 'function' ||
      typeof SpeechSynthesisUtterance !== 'function'
    ) {
      setVoiceError('Speech output is not supported in this browser.')
      return
    }

    const speechText = formatSpeechText(item.text)
    if (!speechText) {
      return
    }

    stopVoiceInput({ discardTranscript: true })
    stopSpeechPlayback()
    setVoiceError('')

    const utterance = new SpeechSynthesisUtterance(speechText)
    const preferredLanguage = navigator.language?.toLowerCase()
    let availableVoices = []

    if (typeof synthesis.getVoices === 'function') {
      try {
        availableVoices = synthesis.getVoices()
      } catch {
        availableVoices = []
      }
    }
    const voice = availableVoices.find(
      candidate => candidate.lang?.toLowerCase() === preferredLanguage
    ) || availableVoices.find(
      candidate => candidate.lang?.toLowerCase() === 'en-in'
    ) || availableVoices.find(
      candidate => candidate.lang?.toLowerCase().startsWith('en-')
    )

    utterance.lang = navigator.language || 'en-IN'

    if (voice) {
      utterance.voice = voice
    }

    const activeUtterance = {
      messageId: item.id,
      utterance,
    }
    speechUtteranceRef.current = activeUtterance
    setSpeakingMessageId(item.id)

    utterance.onend = () => {
      if (speechUtteranceRef.current !== activeUtterance) return

      speechUtteranceRef.current = null
      setSpeakingMessageId(null)
    }

    utterance.onerror = () => {
      if (speechUtteranceRef.current !== activeUtterance) return

      speechUtteranceRef.current = null
      setSpeakingMessageId(null)
      setVoiceError(
        'Unable to play this response aloud. Check your browser voice and audio settings.'
      )
    }

    try {
      synthesis.speak(utterance)
    } catch {
      if (speechUtteranceRef.current === activeUtterance) {
        speechUtteranceRef.current = null
        setSpeakingMessageId(null)
        setVoiceError(
          'Unable to play this response aloud. Check your browser voice and audio settings.'
        )
      }
    }
  }

  // Stop voice input.
  function stopVoiceInput({ discardTranscript = false } = {}) {
    const recognition = recognitionRef.current

    if (discardTranscript) {
      voiceSessionSequenceRef.current += 1
      voiceActiveRef.current = false
      recognitionRef.current = null
      voiceDraftKeyRef.current = ''
      voiceBaseDraftRef.current = ''
      voiceFinalTranscriptRef.current = ''
      setIsListening(false)
    }

    if (recognition) {
      try {
        if (discardTranscript && typeof recognition.abort === 'function') {
          recognition.abort()
        } else {
          recognition.stop()
        }
      } catch {
        // Recognition may already have stopped.
      }
    }
  }

  // Start voice input.
  async function startVoiceInput() {
    const SpeechRecognition =
      window.SpeechRecognition ||
      window.webkitSpeechRecognition

    if (!SpeechRecognition) {
      setVoiceError(
        'Voice input is not supported in this browser. Please try Chrome or Edge.'
      )
      return
    }

    if (window.isSecureContext === false) {
      setVoiceError(
        'Voice input requires HTTPS or localhost.'
      )
      return
    }

    if (
      requestInFlightRef.current !== null ||
      historyLoading ||
      editingMessageId
    ) {
      return
    }

    if (voiceActiveRef.current || recognitionRef.current) return

    if (navigator.permissions?.query) {
      try {
        const permissionStatus = await navigator.permissions.query({
          name: 'microphone',
        })
        if (permissionStatus.state === 'denied') {
          setVoiceError(
            'Microphone permission was denied. Please allow microphone access in your browser settings.'
          )
          return
        }
      } catch {
        // Some browsers do not support querying microphone permissions.
      }
    }

    if (
      requestInFlightRef.current !== null ||
      historyLoading ||
      editingMessageId ||
      voiceActiveRef.current ||
      recognitionRef.current
    ) {
      return
    }

    stopSpeechPlayback()
    setVoiceError('')
    setMessageNotice('')

    let recognition

    try {
      recognition = new SpeechRecognition()
    } catch {
      setVoiceError('Unable to initialize voice input. Please try again.')
      return
    }

    const voiceSessionId = ++voiceSessionSequenceRef.current
    const draftKey = currentDraftKey()

    recognition.lang = 'en-IN'
    recognition.continuous = true
    recognition.interimResults = true
    recognition.maxAlternatives = 1

    voiceDraftKeyRef.current = draftKey
    voiceBaseDraftRef.current = (draftsRef.current[draftKey] ?? message).trim()
    voiceFinalTranscriptRef.current = ''

    recognition.onstart = () => {
      if (
        voiceSessionSequenceRef.current !== voiceSessionId ||
        recognitionRef.current !== recognition
      ) {
        return
      }

      voiceActiveRef.current = true
      setIsListening(true)
      setVoiceError('')
    }

    recognition.onresult = event => {
      if (
        voiceSessionSequenceRef.current !== voiceSessionId ||
        recognitionRef.current !== recognition ||
        !voiceActiveRef.current
      ) {
        return
      }

      let finalTranscript = ''
      let interimTranscript = ''

      // Only process results from this event onwards.
      // This prevents previously finalized words from being duplicated.
      for (
        let i = event.resultIndex;
        i < event.results.length;
        i++
      ) {
        const transcript = event.results[i][0].transcript

        if (event.results[i].isFinal) {
          finalTranscript += `${transcript} `
        } else {
          interimTranscript += transcript
        }
      }

      voiceFinalTranscriptRef.current += finalTranscript

      const speechSuffix = [
        voiceFinalTranscriptRef.current.trim(),
        interimTranscript.trim(),
      ]
        .filter(Boolean)
        .join(' ')

      const combinedText = speechSuffix
        ? [voiceBaseDraftRef.current.trimEnd(), speechSuffix]
            .filter(Boolean)
            .join(' ')
        : voiceBaseDraftRef.current

      updateVoiceDraft(combinedText)
    }

    recognition.onerror = event => {
      if (voiceSessionSequenceRef.current !== voiceSessionId) return

      if (
        event.error === 'not-allowed' ||
        event.error === 'service-not-allowed'
      ) {
        voiceActiveRef.current = false
        recognitionRef.current = null
        voiceDraftKeyRef.current = ''
        setIsListening(false)
        setVoiceError(
          'Microphone permission was denied. Please allow microphone access in your browser settings.'
        )
      } else if (event.error === 'audio-capture') {
        voiceActiveRef.current = false
        recognitionRef.current = null
        voiceDraftKeyRef.current = ''
        setIsListening(false)
        setVoiceError(
          'No microphone was detected. Please check your microphone connection.'
        )
      } else if (event.error === 'network') {
        voiceActiveRef.current = false
        recognitionRef.current = null
        voiceDraftKeyRef.current = ''
        setIsListening(false)
        setVoiceError(
          'Voice recognition needs a network connection. Please try again.'
        )
      } else if (
        event.error !== 'aborted' &&
        event.error !== 'no-speech'
      ) {
        voiceActiveRef.current = false
        recognitionRef.current = null
        voiceDraftKeyRef.current = ''
        setIsListening(false)
        setVoiceError(`Voice input error: ${event.error}`)
      }
    }

    recognition.onend = () => {
      if (
        voiceSessionSequenceRef.current !== voiceSessionId ||
        recognitionRef.current !== recognition
      ) {
        return
      }

      const appendedFinal = voiceFinalTranscriptRef.current.trim()
      const finalText = appendedFinal
        ? [voiceBaseDraftRef.current.trimEnd(), appendedFinal]
            .filter(Boolean)
            .join(' ')
        : voiceBaseDraftRef.current

      updateVoiceDraft(finalText)

      voiceActiveRef.current = false
      setIsListening(false)
      recognitionRef.current = null
      voiceDraftKeyRef.current = ''
      voiceBaseDraftRef.current = ''
      voiceFinalTranscriptRef.current = ''
    }

    recognitionRef.current = recognition

    try {
      recognition.start()
    } catch {
      if (voiceSessionSequenceRef.current === voiceSessionId) {
        setVoiceError('Unable to start voice input. Please try again.')
        recognitionRef.current = null
        voiceActiveRef.current = false
        voiceDraftKeyRef.current = ''
        voiceBaseDraftRef.current = ''
        voiceFinalTranscriptRef.current = ''
        setIsListening(false)
      }
    }
  }

  // Toggle voice input.
  function toggleVoiceInput() {
    if (voiceActiveRef.current || recognitionRef.current) {
      stopVoiceInput({ discardTranscript: true })
    stopSpeechPlayback()
    } else {
      void startVoiceInput()
    }
  }

  // Clean up voice recognition when the app unmounts.
  useEffect(() => {
    return () => {
      voiceSessionSequenceRef.current += 1

      const recognition = recognitionRef.current
      recognitionRef.current = null

      if (recognition) {
        try {
          recognition.abort()
        } catch {
          // Recognition may already have stopped.
        }
      }

      speechUtteranceRef.current = null
      window.speechSynthesis?.cancel()
    }
  }, [])

  const refreshConversationMessages = useCallback(async id => {
    const sessionSequence = sessionSequenceRef.current
    const requestId =
      (historySequenceByConversationRef.current.get(id) || 0) + 1

    historySequenceByConversationRef.current.set(id, requestId)

    const data = await api.messages(id)

    if (
      sessionSequenceRef.current === sessionSequence &&
      historySequenceByConversationRef.current.get(id) === requestId
    ) {
      setMessagesByConversation(previous => {
        const loadedMessages = normalizeMessages(data)
        const currentMessages = previous[id] || []

        const pendingAssistant = currentMessages.find(
          item => item.sender === 'assistant' && item.streaming
        )

        if (
          pendingAssistant &&
          loadedMessages[loadedMessages.length - 1]?.sender !== 'assistant'
        ) {
          loadedMessages.push(pendingAssistant)
        }

        return {
          ...previous,
          [id]: loadedMessages,
        }
      })
    }
  }, [])

  // Copy message.
  async function copyMessage(text) {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text)
      } else {
        const textarea = document.createElement('textarea')
        textarea.value = text
        textarea.style.position = 'fixed'
        textarea.style.opacity = '0'

        document.body.appendChild(textarea)
        textarea.select()

        const copied = document.execCommand('copy')
        textarea.remove()

        if (!copied) {
          throw new Error('Copy failed')
        }
      }

      setMessageNotice('Copied to clipboard.')
    } catch {
      setMessageNotice('Unable to copy this message.')
    }

    window.setTimeout(() => {
      setMessageNotice('')
    }, 2000)
  }

  // Start editing a user message.
  function startEditingMessage(item) {
    if (
      item.sender !== 'user' ||
      loading ||
      historyLoading ||
      requestInFlightRef.current !== null
    ) {
      return
    }

    stopVoiceInput({ discardTranscript: true })
    stopSpeechPlayback()

    setEditingMessageId(item.id)
    setEditDraft(item.text)
    setMessageNotice('')

    window.setTimeout(() => {
      textareaRef.current?.focus()
    }, 0)
  }

  useEffect(() => {
    document.documentElement.dataset.theme = appSettings.theme
  }, [appSettings.theme])

  // Restore login.
  useEffect(() => {
    async function restoreSession() {
      const token = sessionStorage.getItem('twiggy_token')

      if (token) {
        try {
          const profile = await api.me()
          setUser(profile)
          const loadedSettings = loadUserAppSettings(profile.id)
          setAppSettings(loadedSettings)
          const savedView = sessionStorage.getItem(workspaceViewKey(profile.id))
          if (savedView === 'restaurants' || savedView === 'orders' || savedView === 'conversations') {
            setWorkspaceView(savedView)
          }
        } catch {
          sessionStorage.removeItem('twiggy_token')
        }
      }

      setChecking(false)
    }

    restoreSession()
  }, [])

  // Load conversations.
  const loadConversations = useCallback(async () => {
    if (!user?.id) return

    const sessionSequence = sessionSequenceRef.current
    const requestId = ++conversationsRequestRef.current

    try {
      const data = await api.conversations(user.id)

      if (
        sessionSequenceRef.current === sessionSequence &&
        conversationsRequestRef.current === requestId
      ) {
        setConversations(data)

        if (
          conversationRestoreUserRef.current !== user.id &&
          selectionSequenceRef.current === 0
        ) {
          conversationRestoreUserRef.current = user.id

          const storageKey = selectedConversationKey(user.id)
          const selectedId = sessionStorage.getItem(storageKey)

          const savedConversation = data.find(
            item => item.id === selectedId
          )

          if (savedConversation) {
            void selectConversationRef.current?.(savedConversation)
          } else if (selectedId) {
            sessionStorage.removeItem(storageKey)
          }
        }
      }
    } catch (err) {
      if (
        sessionSequenceRef.current === sessionSequence &&
        conversationsRequestRef.current === requestId
      ) {
        setError(err.message)
      }
    }
  }, [user])

  // Load cart.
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

  // Automatic scroll.
  const isStreamingMessage = Boolean(messages[messages.length - 1]?.streaming)
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: isStreamingMessage ? 'auto' : 'smooth',
      block: 'end',
    })
  }, [messages, loading, isStreamingMessage])

  const handleAuthenticated = useCallback(profile => {
    setUser(profile)
    const loadedSettings = loadUserAppSettings(profile.id)
    setAppSettings(loadedSettings)
    const savedView = sessionStorage.getItem(workspaceViewKey(profile.id))
    if (savedView === 'restaurants' || savedView === 'orders' || savedView === 'conversations') {
      setWorkspaceView(savedView)
    } else {
      setWorkspaceView('conversations')
    }
  }, [])

  const updateAppSettings = useCallback(nextSettings => {
    setAppSettings(nextSettings)
    if (user?.id) {
      localStorage.setItem(appSettingsKey(user.id), JSON.stringify(nextSettings))
    }
    if (!nextSettings.voiceInputEnabled) {
      stopVoiceInput({ discardTranscript: true })
    }
  }, [user])

  const switchWorkspaceView = useCallback(nextView => {
    setWorkspaceView(nextView)
    if (user?.id) {
      sessionStorage.setItem(workspaceViewKey(user.id), nextView)
    }
  }, [user])

  const handleCartMutated = useCallback(nextCart => {
    setCart(nextCart)
    setCartPreview(null)
    setStage1Status('idle')
    setStage2Status('idle')
    setStage2Message('')
    setCartAdditionalConfirmed(false)
    setCartCheckoutError('')
    setLastPlacedOrder(null)
  }, [])

  async function handleCartQuantityChange(dishId, delta) {
    setCartActionLoadingId(dishId)
    setCartCheckoutError('')
    setLastPlacedOrder(null)
    try {
      const updated = delta > 0
        ? await api.addToCart(dishId, delta)
        : await api.removeFromCart(dishId, Math.abs(delta))
      setCart(updated)
      setCartPreview(null)
      setStage1Status('idle')
      setStage2Status('idle')
      setStage2Message('')
      setCartAdditionalConfirmed(false)
    } catch (err) {
      setCartCheckoutError(err.message || 'Unable to update cart.')
    } finally {
      setCartActionLoadingId(null)
    }
  }

  async function handleCartRemoveItem(dishId) {
    setCartActionLoadingId(dishId)
    setCartCheckoutError('')
    setLastPlacedOrder(null)
    try {
      const updated = await api.removeFromCart(dishId)
      setCart(updated)
      setCartPreview(null)
      setStage1Status('idle')
      setStage2Status('idle')
      setStage2Message('')
      setCartAdditionalConfirmed(false)
    } catch (err) {
      setCartCheckoutError(err.message || 'Unable to remove item.')
    } finally {
      setCartActionLoadingId(null)
    }
  }

  async function handleCartPreview() {
    setCartPreviewLoading(true)
    setCartCheckoutError('')
    setLastPlacedOrder(null)
    setStage1Status('idle')
    setStage2Status('idle')
    setStage2Message('')
    setCartAdditionalConfirmed(false)
    try {
      const preview = await api.previewOrder()
      setCartPreview(preview)
      setStage1Status(preview.stage_1_status || 'COMPLETED')
    } catch (err) {
      setCartPreview(null)
      setStage1Status('FAILED')
      setCartCheckoutError(err.message || 'Unable to preview order.')
    } finally {
      setCartPreviewLoading(false)
    }
  }

  async function handleVerifyFinalOrder() {
    if (!cartPreview || stage2Loading) return
    setStage2Loading(true)
    setCartCheckoutError('')
    setStage2Message('')
    try {
      const verification = await api.verifyOrder(cartPreview.confirmation_id)
      if (verification.stage_2_status === 'COMPLETED') {
        setStage2Status('COMPLETED')
        setStage2Message(verification.message || 'Final order verification passed.')
      } else {
        setStage2Status('FAILED')
        setStage2Message(verification.message || 'Order details changed after preview.')
        setCartAdditionalConfirmed(false)
        if (verification.fresh_preview) {
          setCartPreview(verification.fresh_preview)
          setStage1Status(verification.fresh_preview.stage_1_status || 'COMPLETED')
          void loadCart()
        }
      }
    } catch (err) {
      setStage2Status('FAILED')
      setStage2Message(err.message || 'Final order verification failed.')
    } finally {
      setStage2Loading(false)
    }
  }

  async function handlePlaceCartOrder() {
    if (
      !cartPreview ||
      placingCartOrder ||
      stage1Status !== 'COMPLETED' ||
      stage2Status !== 'COMPLETED'
    ) {
      return
    }
    if (cartPreview.requires_additional_confirmation && !cartAdditionalConfirmed) {
      setCartCheckoutError('Please explicitly confirm the high-value order total above ₹2,000.')
      return
    }

    setPlacingCartOrder(true)
    setCartCheckoutError('')
    try {
      let additionalId = null
      if (cartPreview.requires_additional_confirmation) {
        const ack = await api.confirmAdditionalOrder(
          cartPreview.confirmation_id,
          cartPreview.total
        )
        additionalId = ack.additional_confirmation_id
      }
      const order = await api.placeOrder(cartPreview.confirmation_id, additionalId)
      setLastPlacedOrder(order)
      setHighlightedOrderId(order.id)
      setCartPreview(null)
      setStage1Status('idle')
      setStage2Status('idle')
      setStage2Message('')
      setCartAdditionalConfirmed(false)
      void loadCart()
    } catch (err) {
      setStage2Status('FAILED')
      setStage2Message(err.message || 'Final verification failed during order placement.')
      setCartCheckoutError(err.message || 'Unable to place order.')
      setCartAdditionalConfirmed(false)
    } finally {
      setPlacingCartOrder(false)
    }
  }

  // Load old messages.
  const selectConversation = useCallback(async conversation => {
    stopVoiceInput({ discardTranscript: true })
    stopSpeechPlayback()
    switchWorkspaceView('conversations')

    const selectionSequence = ++selectionSequenceRef.current
    const historySequence = ++historySequenceRef.current
    const sessionSequence = sessionSequenceRef.current

    conversationIdRef.current = conversation.id

    if (user?.id) {
      sessionStorage.setItem(
        selectedConversationKey(user.id),
        conversation.id
      )
    }

    setConversationId(conversation.id)
    setMessage(
      draftsRef.current[`conversation:${conversation.id}`] || ''
    )
    setError(conversationErrors[conversation.id] || '')
    setHistoryLoading(true)

    setEditingMessageId(null)
    setEditDraft('')
    setVoiceError('')

    try {
      await refreshConversationMessages(conversation.id)
    } catch (err) {
      if (
        sessionSequenceRef.current === sessionSequence &&
        selectionSequenceRef.current === selectionSequence &&
        conversationIdRef.current === conversation.id
      ) {
        setError(err.message)
      }
    } finally {
      if (
        sessionSequenceRef.current === sessionSequence &&
        historySequenceRef.current === historySequence
      ) {
        setHistoryLoading(false)

        if (conversationIdRef.current === conversation.id) {
          textareaRef.current?.focus()
        }
      }
    }
  }, [conversationErrors, refreshConversationMessages, switchWorkspaceView, user])

  useEffect(() => {
    selectConversationRef.current = selectConversation
  }, [selectConversation])

  // New chat.
  function startNewChat() {
    stopVoiceInput({ discardTranscript: true })
    stopSpeechPlayback()
    switchWorkspaceView('conversations')

    const wasConversationSelected =
      conversationIdRef.current !== null

    selectionSequenceRef.current += 1
    historySequenceRef.current += 1
    conversationIdRef.current = null

    setEditingMessageId(null)
    setEditDraft('')
    setVoiceError('')

    if (user?.id) {
      sessionStorage.removeItem(selectedConversationKey(user.id))
    }

    if (
      requestInFlightRef.current !== null ||
      (
        wasConversationSelected &&
        !(draftsRef.current[currentDraftKeyRef.current] || '').trim()
      )
    ) {
      currentDraftKeyRef.current =
        `new:${++draftSequenceRef.current}`

      setCurrentDraftKeyState(currentDraftKeyRef.current)
    }

    setConversationId(null)
    setMessage(
      draftsRef.current[currentDraftKeyRef.current] || ''
    )
    setError('')
    setHistoryLoading(false)

    textareaRef.current?.focus()
  }

  // Send message.
  async function submitMessage(value, options = {}) {
    const text = value.trim()

    if (
      !text ||
      requestInFlightRef.current !== null ||
      (historyLoading && !options.allowDuringHistoryLoad) ||
      !user
    ) {
      return
    }

    stopVoiceInput({ discardTranscript: true })
    stopSpeechPlayback()

    const consumesComposerDraft = options.consumeDraft === false
      ? false
      : value === message

    const submittedDraftKey = currentDraftKey()
    const selectionSequence = selectionSequenceRef.current
    const sessionSequence = sessionSequenceRef.current
    const requestId = ++messageSequenceRef.current
    const originalConversationId = conversationIdRef.current

    requestInFlightRef.current = requestId

    setActiveRequest({
      requestId,
      conversationId: originalConversationId,
      draftKey: submittedDraftKey,
    })

    if (consumesComposerDraft) {
      draftsRef.current[submittedDraftKey] = ''
      setMessage('')
    }

    setError('')

    if (originalConversationId) {
      setConversationErrors(previous => {
        const next = { ...previous }
        delete next[originalConversationId]
        return next
      })
    }

    let activeId = originalConversationId
    let optimisticMessagesAdded = false

    const temporaryUserId = `user-${requestId}`
    const temporaryAssistantId = `assistant-${requestId}`

    let completeResponse = ''

    try {
      // Create conversation if new.
      if (!activeId) {
        const conversation = await api.createConversation(
          user.id,
          text.slice(0, 60)
        )

        if (!conversation?.id) {
          throw new Error('Unable to create a conversation.')
        }

        activeId = conversation.id

        if (sessionSequenceRef.current === sessionSequence) {
          setConversations(previous => [
            conversation,
            ...previous.filter(item => item.id !== conversation.id),
          ])

          void loadConversations()
        }

        setActiveRequest(previous =>
          previous?.requestId === requestId
            ? { ...previous, conversationId: activeId }
            : previous
        )

        const pendingDraft =
          draftsRef.current[submittedDraftKey] || ''

        delete draftsRef.current[submittedDraftKey]

        draftsRef.current[`conversation:${activeId}`] = pendingDraft

        if (
          selectionSequenceRef.current === selectionSequence &&
          conversationIdRef.current === null &&
          currentDraftKeyRef.current === submittedDraftKey
        ) {
          conversationIdRef.current = activeId
          setConversationId(activeId)
          setMessage(pendingDraft)

          sessionStorage.setItem(
            selectedConversationKey(user.id),
            activeId
          )
        }
      }

      // Display user message.
      if (sessionSequenceRef.current === sessionSequence) {
        setMessagesByConversation(previous => ({
          ...previous,
          [activeId]: [
            ...(previous[activeId] || []),
            {
              id: temporaryUserId,
              text,
              sender: 'user',
            },
            {
              id: temporaryAssistantId,
              text: '',
              sender: 'assistant',
              streaming: true,
            },
          ],
        }))

        optimisticMessagesAdded = true
      }

      // Stream response from Twiggy.
      await api.streamChat(
        activeId,
        text,
        chunk => {
          completeResponse += chunk

          if (sessionSequenceRef.current === sessionSequence) {
            if (streamingRenderFrameRef.current === null) {
              streamingRenderFrameRef.current =
                window.requestAnimationFrame(() => {
                  streamingRenderFrameRef.current = null

                  if (
                    sessionSequenceRef.current !== sessionSequence
                  ) {
                    return
                  }

                  setMessagesByConversation(previous => ({
                    ...previous,
                    [activeId]: (previous[activeId] || []).map(item =>
                      item.id === temporaryAssistantId
                        ? {
                            ...item,
                            text: completeResponse,
                            streaming: true,
                          }
                        : item
                    ),
                  }))
                })
            }
          }
        }
      )

      if (streamingRenderFrameRef.current !== null) {
        window.cancelAnimationFrame(
          streamingRenderFrameRef.current
        )
        streamingRenderFrameRef.current = null
      }

      if (!completeResponse.trim()) {
        throw new Error(
          'Twiggy returned an empty response. Please try again.'
        )
      }

      // Finish streaming.
      if (sessionSequenceRef.current === sessionSequence) {
        setMessagesByConversation(previous => {
          const current = previous[activeId] || []
          const lastMessage = current[current.length - 1]

          const hasUser = current.some(
            item => item.id === temporaryUserId
          ) || (
            lastMessage?.sender === 'user' &&
            lastMessage.text === text
          )

          const hasAssistant = current.some(
            item => item.id === temporaryAssistantId
          )

          return {
            ...previous,

            [activeId]: [
              ...(hasUser
                ? current.map(item =>
                    item.id === temporaryAssistantId
                      ? {
                          ...item,
                          text: completeResponse,
                          streaming: false,
                        }
                      : item
                  )
                : current),

              ...(!hasUser
                ? [{
                    id: temporaryUserId,
                    text,
                    sender: 'user',
                  }]
                : []),

              ...(!hasAssistant
                ? [{
                    id: temporaryAssistantId,
                    text: completeResponse,
                    sender: 'assistant',
                    streaming: false,
                  }]
                : []),
            ],
          }
        })
      }

      // Refresh saved messages.
      if (sessionSequenceRef.current === sessionSequence) {
        try {
          await refreshConversationMessages(activeId)
        } catch (refreshError) {
          if (conversationIdRef.current === activeId) {
            setError(
              `Twiggy responded, but the saved conversation could not be refreshed: ${refreshError.message}`
            )
          }
        }
      }

      if (sessionSequenceRef.current === sessionSequence) {
        setConversationErrors(previous => {
          if (!previous[activeId]) return previous

          const next = { ...previous }
          delete next[activeId]

          return next
        })

        void loadConversations()
        void loadCart()

        if (appSettings.autoSpeakResponses) {
          toggleSpeechPlaybackRef.current({
            id: temporaryAssistantId,
            text: completeResponse,
          })
        }
      }

    } catch (err) {
      if (streamingRenderFrameRef.current !== null) {
        window.cancelAnimationFrame(
          streamingRenderFrameRef.current
        )
        streamingRenderFrameRef.current = null
      }

      const requestError = completeResponse.trim()
        ? 'The connection was interrupted. The partial response is shown; try again if needed.'
        : err.message || 'Unable to send your message.'

      if (sessionSequenceRef.current === sessionSequence) {
        if (activeId) {
          setConversationErrors(previous => ({
            ...previous,
            [activeId]: requestError,
          }))
        }

        const isCurrentConversation = activeId
          ? conversationIdRef.current === activeId
          : conversationIdRef.current === null &&
            currentDraftKeyRef.current === submittedDraftKey

        if (isCurrentConversation) {
          setError(requestError)
        }
      }

      if (
        optimisticMessagesAdded &&
        sessionSequenceRef.current === sessionSequence
      ) {
        setMessagesByConversation(previous => ({
          ...previous,

          [activeId]: completeResponse.trim()
            ? (previous[activeId] || []).map(item =>
                item.id === temporaryAssistantId
                  ? {
                      ...item,
                      text: `${completeResponse}\n\nConnection interrupted.`,
                      streaming: false,
                    }
                  : item
              )
            : (previous[activeId] || []).filter(
                item =>
                  item.id !== temporaryUserId &&
                  item.id !== temporaryAssistantId
              ),
        }))
      }

      if (
        consumesComposerDraft &&
        !completeResponse.trim() &&
        sessionSequenceRef.current === sessionSequence
      ) {
        const restoreDraftKey = activeId
          ? `conversation:${activeId}`
          : submittedDraftKey

        if (!(draftsRef.current[restoreDraftKey] || '').trim()) {
          draftsRef.current[restoreDraftKey] = text
        }

        if (currentDraftKey() === restoreDraftKey) {
          setMessage(text)
        }
      }

    } finally {
      if (
        sessionSequenceRef.current === sessionSequence &&
        sessionStorage.getItem('twiggy_token') &&
        /Updating your cart\.\.\.|Checking your cart\.\.\.|Processing the order you confirmed\.\.\.|Your order was placed\./.test(
          completeResponse
        )
      ) {
        void loadCart()
      }

      if (requestInFlightRef.current === requestId) {
        requestInFlightRef.current = null

        setActiveRequest(previous =>
          previous?.requestId === requestId ? null : previous
        )
      }
    }
  }

  // Create a branch and send an edited or regenerated message.
  async function branchAndSend(throughMessageId, text) {
    const cleanText = text.trim()

    if (
      !conversationIdRef.current ||
      requestInFlightRef.current !== null ||
      !cleanText
    ) {
      return
    }

    stopVoiceInput({ discardTranscript: true })
    stopSpeechPlayback()

    const sourceId = conversationIdRef.current

    const sourceConversation = conversations.find(
      item => item.id === sourceId
    )

    const sessionSequence = sessionSequenceRef.current

    try {
      setError('')
      setHistoryLoading(true)

      const branch = await api.branchConversation(
        sourceId,
        throughMessageId,
        sourceConversation?.title
          ? `${sourceConversation.title} (edited)`
          : 'Edited conversation'
      )

      if (!branch?.id) {
        throw new Error('Unable to create the edited conversation.')
      }

      const branchMessages = await api.messages(branch.id)

      if (sessionSequenceRef.current !== sessionSequence) {
        return
      }

      const normalized = normalizeMessages(branchMessages)

      conversationIdRef.current = branch.id

      selectionSequenceRef.current += 1
      historySequenceRef.current += 1

      setConversationId(branch.id)

      if (user?.id) {
        sessionStorage.setItem(
          selectedConversationKey(user.id),
          branch.id
        )
      }

      setMessagesByConversation(previous => ({
        ...previous,
        [branch.id]: normalized,
      }))

      setConversations(previous => [
        branch,
        ...previous.filter(item => item.id !== branch.id),
      ])

      draftsRef.current[`conversation:${branch.id}`] = ''

      setMessage('')
      setEditingMessageId(null)
      setEditDraft('')
      setHistoryLoading(false)

      void loadConversations()

      await submitMessage(cleanText, {
        allowDuringHistoryLoad: true,
        consumeDraft: false,
      })

    } catch (err) {
      if (sessionSequenceRef.current === sessionSequence) {
        setHistoryLoading(false)
        setError(
          err.message || 'Unable to create the edited conversation.'
        )
      }
    }
  }

  // Save edited message.
  async function saveEditedMessage() {
    const index = messages.findIndex(
      item => item.id === editingMessageId
    )

    if (index === -1 || !editDraft.trim()) return

    if (requestInFlightRef.current !== null) return

    const previousMessage = messages[index - 1]

    const throughMessageId = previousMessage
      ? previousMessage.id
      : null

    await branchAndSend(
      throughMessageId,
      editDraft
    )
  }

  // Regenerate assistant response.
  async function regenerateMessage(index) {
    const assistantMessage = messages[index]

    if (
      assistantMessage?.sender !== 'assistant' ||
      loading ||
      historyLoading ||
      requestInFlightRef.current !== null
    ) {
      return
    }

    let previousUserMessage = null

    for (let i = index - 1; i >= 0; i--) {
      if (messages[i].sender === 'user') {
        previousUserMessage = messages[i]
        break
      }
    }

    if (!previousUserMessage) return

    await branchAndSend(
      previousUserMessage.id,
      previousUserMessage.text
    )
  }

  // Send message with streaming.
  function sendMessage(e) {
    e.preventDefault()
    return submitMessage(message)
  }

  // Delete conversation.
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

  // Logout.
  function logout() {
    stopVoiceInput({ discardTranscript: true })
    stopSpeechPlayback()

    sessionSequenceRef.current += 1
    conversationsRequestRef.current += 1
    historySequenceRef.current += 1
    selectionSequenceRef.current = 0

    requestInFlightRef.current = null
    setActiveRequest(null)

    sessionStorage.removeItem('twiggy_token')

    cartRequestRef.current += 1

    if (streamingRenderFrameRef.current !== null) {
      window.cancelAnimationFrame(
        streamingRenderFrameRef.current
      )
      streamingRenderFrameRef.current = null
    }

    conversationIdRef.current = null

    if (user?.id) {
      sessionStorage.removeItem(selectedConversationKey(user.id))
    }

    conversationRestoreUserRef.current = null

    setUser(null)
    setMessagesByConversation({})
    setConversations([])
    setConversationId(null)
    setConversationErrors({})

    draftsRef.current = {}

    currentDraftKeyRef.current =
      `new:${++draftSequenceRef.current}`

    setCurrentDraftKeyState(currentDraftKeyRef.current)
    setMessage('')
    setError('')

    setEditingMessageId(null)
    setEditDraft('')
    setMessageNotice('')
    setVoiceError('')
    setIsListening(false)

    setCart({ items: [], total: 0 })
    setCartError('')
    setCartOpen(false)
    setCartPreview(null)
    setStage1Status('idle')
    setStage2Status('idle')
    setStage2Message('')
    setCartCheckoutError('')
    setLastPlacedOrder(null)
    setModalTab(null)
    setWorkspaceView('conversations')
    setAppSettings({ ...DEFAULT_APP_SETTINGS })
  }

  const cartItemCount = useMemo(
    () => cart.items.reduce(
      (count, item) => count + item.quantity,
      0
    ),
    [cart.items]
  )

  const submitMessageRef = useRef(submitMessage)
  const toggleSpeechPlaybackRef = useRef(toggleSpeechPlayback)
  const startEditingMessageRef = useRef(startEditingMessage)
  const regenerateMessageRef = useRef(regenerateMessage)
  const copyMessageRef = useRef(copyMessage)

  useEffect(() => {
    submitMessageRef.current = submitMessage
    toggleSpeechPlaybackRef.current = toggleSpeechPlayback
    startEditingMessageRef.current = startEditingMessage
    regenerateMessageRef.current = regenerateMessage
    copyMessageRef.current = copyMessage
  })

  const handleConfirmOrder = useCallback(text => {
    void submitMessageRef.current(text)
  }, [])

  const handleToggleSpeech = useCallback(item => {
    toggleSpeechPlaybackRef.current(item)
  }, [])

  const handleStartEdit = useCallback(item => {
    startEditingMessageRef.current(item)
  }, [])

  const handleRegenerate = useCallback(index => {
    void regenerateMessageRef.current(index)
  }, [])

  const handleCopyMessage = useCallback(text => {
    void copyMessageRef.current(text)
  }, [])

  const messageActionsDisabled =
    loading || historyLoading || activeRequest !== null

  // Loading screen.
  if (checking) {
    return <div className="auth-screen">Preparing Twiggy...</div>
  }

  // Login screen.
  if (!user) {
    return <Auth onAuthenticated={handleAuthenticated} />
  }

  return (
    <div className="app-shell" data-theme={appSettings.theme}>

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

            <button
              type="button"
              className={`sidebar-link ${workspaceView === 'conversations' ? 'active' : ''}`}
              onClick={() => switchWorkspaceView('conversations')}
            >
              <MessageSquare size={17} />
              <span>Conversations</span>
            </button>

            <button
              type="button"
              className={`sidebar-link ${workspaceView === 'restaurants' ? 'active' : ''}`}
              onClick={() => switchWorkspaceView('restaurants')}
            >
              <Store size={17} />
              <span>Restaurants</span>
            </button>

            <button
              type="button"
              className={`sidebar-link ${workspaceView === 'orders' ? 'active' : ''}`}
              onClick={() => switchWorkspaceView('orders')}
            >
              <Package size={17} />
              <span>Orders</span>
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

            <button
              type="button"
              className="sidebar-link"
              onClick={() => setModalTab('settings')}
            >
              <Settings size={18} />
              <span>Settings</span>
            </button>

            <div className="profile-card">

              <button
                type="button"
                className="profile-trigger"
                onClick={() => setModalTab('profile')}
                title="Edit profile"
                aria-label="Edit profile"
              >
                <div className="avatar">
                  <User size={18} />
                </div>

                <div className="profile-info">
                  <span className="profile-name">
                    {user.display_name || user.email}
                  </span>

                  <span className="profile-status">
                    Edit profile · {user.diet} · ₹{user.budget}
                  </span>
                </div>
              </button>

              <button
                type="button"
                className="icon-button"
                title="Log out"
                aria-label="Log out"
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
              {workspaceView === 'restaurants'
                ? 'Restaurants'
                : workspaceView === 'orders'
                  ? 'Orders'
                  : 'Conversation'}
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

        {/* WORKSPACE CONTENT */}
        {workspaceView === 'restaurants' ? (
          <RestaurantsView
            user={user}
            onCartUpdated={handleCartMutated}
            onOpenCart={() => setCartOpen(true)}
          />
        ) : workspaceView === 'orders' ? (
          <OrdersView highlightedOrderId={highlightedOrderId} />
        ) : (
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

              <div className="welcome-intro">
                <div className="welcome-intro-copy">

                  <div className="welcome-symbol">
                    <div className="symbol-glow"></div>

                    <Leaf size={37} strokeWidth={1.4} />

                    <Sparkles
                      className="symbol-sparkle"
                      size={18}
                    />
                  </div>

                  <p className="welcome-eyebrow">
                    YOUR TABLE, YOUR WAY
                  </p>

                  <h1>
                    Hello, {user.display_name || 'there'}
                    <span className="heading-period">.</span>
                    <br />

                    <span className="heading-gradient">
                      What are we craving?
                    </span>
                  </h1>

                  <p className="welcome-description">
                    I'm Twiggy. I can help you discover restaurants, explore
                    menus, manage your cart, and follow your orders.
                  </p>

                </div>

                <img
                  className="welcome-illustration"
                  src={restaurantIllustration}
                  alt=""
                  aria-hidden="true"
                />

              </div>

              <div className="suggestion-grid">

                {SUGGESTIONS.map(item => (
                  <button
                    className="suggestion-card"
                    key={item.title}
                    onClick={() => {
                      updateDraft(item.prompt)
                      textareaRef.current?.focus()
                    }}
                  >
                    <span className="suggestion-icon">
                      <item.icon size={17} strokeWidth={1.8} />
                    </span>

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

              {messages.map((item, index) => (
                <MessageRow
                  key={item.id}
                  item={item}
                  index={index}
                  isLast={index === messages.length - 1}
                  isSpeaking={speakingMessageId === item.id}
                  actionsDisabled={messageActionsDisabled}
                  onCopy={handleCopyMessage}
                  onToggleSpeech={handleToggleSpeech}
                  onStartEdit={handleStartEdit}
                  onRegenerate={handleRegenerate}
                  onConfirmOrder={handleConfirmOrder}
                />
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

          {/* COPY NOTICE */}
          {messageNotice && (
            <div className="message-notice">
              {messageNotice}
            </div>
          )}

          {/* MESSAGE COMPOSER */}
          <div className="composer-wrapper">

            {/* EDIT MESSAGE PANEL */}
            {editingMessageId && (
              <div className="edit-message-panel">

                <div className="edit-message-heading">
                  <Pencil size={15} />
                  <span>Editing your message</span>
                </div>

                <textarea
                  value={editDraft}
                  onChange={e => setEditDraft(e.target.value)}
                  rows={3}
                  aria-label="Edit your message"
                  placeholder="Edit your message..."
                  onKeyDown={e => {
                    if (
                      e.key === 'Enter' &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault()

                      if (editDraft.trim()) {
                        void saveEditedMessage()
                      }
                    }

                    if (e.key === 'Escape') {
                      setEditingMessageId(null)
                      setEditDraft('')
                    }
                  }}
                />

                <div className="edit-message-actions">

                  <button
                    type="button"
                    className="edit-cancel-button"
                    onClick={() => {
                      setEditingMessageId(null)
                      setEditDraft('')
                    }}
                  >
                    Cancel
                  </button>

                  <button
                    type="button"
                    className="edit-save-button"
                    disabled={
                      !editDraft.trim() ||
                      loading ||
                      historyLoading
                    }
                    onClick={saveEditedMessage}
                  >
                    <Check size={15} />
                    Save and submit
                  </button>

                </div>
              </div>
            )}

            <form
              className="message-composer"
              onSubmit={sendMessage}
            >

              <textarea
                ref={textareaRef}
                value={message}
                onChange={e => updateDraft(e.target.value)}
                onKeyDown={e => {
                  if (
                    e.key === 'Enter' &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault()

                    if (
                      message.trim() &&
                      requestInFlightRef.current === null &&
                      !historyLoading
                    ) {
                      e.currentTarget.form.requestSubmit()
                    }
                  }
                }}
                placeholder="Message Twiggy..."
                rows={1}
              />

              <div className="composer-bottom">

                <div className="composer-tools">

                  {/* VOICE INPUT BUTTON */}
                  {appSettings.voiceInputEnabled && (
                    <button
                      type="button"
                      className={`voice-button ${
                        isListening ? 'voice-button-listening' : ''
                      }`}
                      onClick={toggleVoiceInput}
                      disabled={
                        activeRequest !== null ||
                        historyLoading ||
                        Boolean(editingMessageId)
                      }
                      title={isListening ? 'Stop recording' : 'Speak to Twiggy'}
                      aria-label={
                        isListening ? 'Stop voice input' : 'Start voice input'
                      }
                      aria-pressed={isListening}
                    >
                      {isListening
                        ? <MicOff size={18} />
                        : <Mic size={18} />}
                    </button>
                  )}

                  <span className="composer-hint">
                    Your ideas are safe with Twiggy.
                  </span>

                </div>

                <button
                  type="submit"
                  className="send-button"
                  disabled={
                    !message.trim() ||
                    activeRequest !== null ||
                    historyLoading
                  }
                  aria-label="Send message"
                >
                  <ArrowUp size={19} />
                </button>

              </div>

            </form>

            {/* VOICE STATUS */}
            {isListening && (
              <p className="voice-status" role="status" aria-live="polite">
                <span className="voice-pulse"></span>
                Listening... Speak to Twiggy.
                <button
                  type="button"
                  className="voice-stop-button"
                  onClick={() => stopVoiceInput()}
                >
                  Stop
                </button>
              </p>
            )}

            {voiceError && (
              <p className="voice-error" role="alert">
                {voiceError}
              </p>
            )}

            <p className="disclaimer">
              Twiggy can make mistakes. Always check important information.
            </p>

          </div>

        </div>
        )}
      </main>

      {/* CART BACKDROP */}
      {cartOpen && (
        <button
          type="button"
          className="cart-backdrop"
          aria-label="Close cart panel"
          onClick={() => setCartOpen(false)}
        />
      )}

      {/* CART PANEL */}
      <aside
        className={`cart-panel ${cartOpen ? 'cart-panel-open' : ''}`}
        aria-label="Your cart"
      >

        <div className="cart-panel-header">

          <div>
            <h2>Your cart</h2>
            <span>
              {cartItemCount} {cartItemCount === 1 ? 'item' : 'items'}
            </span>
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
              <RefreshCw
                size={16}
                className={cartLoading ? 'loading-icon' : ''}
              />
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
              <button type="button" onClick={loadCart}>
                Try again
              </button>
            </div>

          ) : cart.items.length === 0 ? (

            <p className="cart-state">
              Your cart is empty. Ask Twiggy to find something delicious.
            </p>

          ) : (

            cart.items.map((item, index) => (
              <article
                className="cart-item"
                key={`${item.dish.id}-${index}`}
              >

                <span className="cart-restaurant">
                  {item.restaurant_name}
                </span>

                <div className="cart-item-heading">
                  <strong>{item.dish.name}</strong>
                  <span>{formatRupees(item.dish.price)}</span>
                </div>

                <div className="cart-item-totals">
                  <div className="cart-qty-controls">
                    <button
                      type="button"
                      className="qty-button"
                      aria-label={`Decrease ${item.dish.name} quantity`}
                      disabled={cartActionLoadingId === item.dish.id}
                      onClick={() => void handleCartQuantityChange(item.dish.id, -1)}
                    >
                      <Minus size={12} />
                    </button>
                    <span>Qty {item.quantity}</span>
                    <button
                      type="button"
                      className="qty-button"
                      aria-label={`Increase ${item.dish.name} quantity`}
                      disabled={cartActionLoadingId === item.dish.id || item.quantity >= 20}
                      onClick={() => void handleCartQuantityChange(item.dish.id, 1)}
                    >
                      <Plus size={12} />
                    </button>
                    <button
                      type="button"
                      className="qty-remove-button"
                      disabled={cartActionLoadingId === item.dish.id}
                      onClick={() => void handleCartRemoveItem(item.dish.id)}
                    >
                      Remove
                    </button>
                  </div>

                  <strong>
                    {formatRupees(item.line_total)}
                  </strong>
                </div>

              </article>
            ))
          )}

          {(stage1Status === 'FAILED' || cartCheckoutError) && (
            <div className="cart-error" role="alert">
              {stage1Status === 'FAILED' && (
                <p className="verification-stage-line">
                  <strong>Stage 1: Order Validation – Failed</strong>
                </p>
              )}
              {cartCheckoutError && <p>{cartCheckoutError}</p>}
            </div>
          )}

          {lastPlacedOrder && (
            <div className="cart-order-success" role="status">
              <strong>Order placed (#{lastPlacedOrder.id.slice(0, 8)})</strong>
              <span>
                Status: {lastPlacedOrder.status} · Total {formatRupees(lastPlacedOrder.total)} · ETA {lastPlacedOrder.eta_minutes} min
              </span>
              <button
                type="button"
                className="primary-button"
                onClick={() => {
                  switchWorkspaceView('orders')
                  setCartOpen(false)
                }}
              >
                Track order
              </button>
            </div>
          )}

          {cartPreview && (
            <div className="cart-preview-box">
              <h4>Two-Step Order Verification</h4>

              <div className="verification-stages">
                <div
                  className={`verification-stage-badge ${
                    stage1Status === 'COMPLETED' ? 'stage-passed' : 'stage-failed'
                  }`}
                >
                  Stage 1: Order Validation – {stage1Status === 'COMPLETED' ? 'Completed' : 'Failed'}
                </div>
                <div
                  className={`verification-stage-badge ${
                    stage2Status === 'COMPLETED'
                      ? 'stage-passed'
                      : stage2Status === 'FAILED'
                        ? 'stage-failed'
                        : 'stage-pending'
                  }`}
                >
                  Stage 2: Final Order Verification –{' '}
                  {stage2Status === 'COMPLETED'
                    ? 'Completed'
                    : stage2Status === 'FAILED'
                      ? 'Failed'
                      : 'Pending'}
                </div>
              </div>

              {stage2Message && (
                <p
                  className={
                    stage2Status === 'FAILED'
                      ? 'verification-msg-error'
                      : 'verification-msg-success'
                  }
                  role="status"
                >
                  {stage2Message}
                </p>
              )}

              <ul className="cart-preview-items">
                {cartPreview.items.map(item => (
                  <li key={item.dish_id}>
                    <span>
                      {item.quantity} × {item.name}
                    </span>
                    <strong>{formatRupees(item.line_total)}</strong>
                  </li>
                ))}
              </ul>

              {cartPreview.exceeds_budget && (
                <p className="cart-budget-warning">
                  Exceeds your saved budget of {formatRupees(cartPreview.budget)}.
                </p>
              )}
              <div className="preview-total-row">
                <span>Delivery fee</span>
                <span>{formatRupees(cartPreview.delivery_fee)}</span>
              </div>
              <div className="preview-total-row">
                <span>ETA</span>
                <span>{cartPreview.eta_minutes} min</span>
              </div>
              <div className="preview-total-row">
                <span>Address</span>
                <span>{cartPreview.delivery_address}</span>
              </div>
              <div className="preview-total-row final-total">
                <span>Exact total</span>
                <strong>{formatRupees(cartPreview.total)}</strong>
              </div>

              {cartPreview.requires_additional_confirmation && (
                <label className="cart-high-value-checkbox">
                  <input
                    type="checkbox"
                    checked={cartAdditionalConfirmed}
                    onChange={e => setCartAdditionalConfirmed(e.target.checked)}
                  />
                  <span>
                    I explicitly confirm placing this high-value order of {formatRupees(cartPreview.total)} (above ₹2,000).
                  </span>
                </label>
              )}

              <div className="cart-checkout-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => {
                    setCartPreview(null)
                    setStage1Status('idle')
                    setStage2Status('idle')
                    setStage2Message('')
                    setCartAdditionalConfirmed(false)
                  }}
                >
                  Cancel
                </button>
                {stage2Status !== 'COMPLETED' && (
                  <button
                    type="button"
                    className="secondary-button"
                    disabled={stage2Loading}
                    onClick={() => void handleVerifyFinalOrder()}
                  >
                    {stage2Loading ? 'Verifying...' : 'Verify Final Order'}
                  </button>
                )}
                <button
                  type="button"
                  className="primary-button"
                  disabled={
                    placingCartOrder ||
                    stage1Status !== 'COMPLETED' ||
                    stage2Status !== 'COMPLETED' ||
                    (cartPreview.requires_additional_confirmation && !cartAdditionalConfirmed)
                  }
                  onClick={() => void handlePlaceCartOrder()}
                >
                  {placingCartOrder
                    ? 'Placing...'
                    : `Place Order (${formatRupees(cartPreview.total)})`}
                </button>
              </div>
            </div>
          )}

        </div>

        <div className="cart-panel-footer">

          <div className="cart-grand-total">
            <span>Server total</span>
            <strong>{formatRupees(cart.total)}</strong>
          </div>

          {cart.items.length > 0 && !cartPreview && (
            <button
              type="button"
              className="primary-button cart-preview-trigger"
              disabled={cartPreviewLoading}
              onClick={() => void handleCartPreview()}
            >
              {cartPreviewLoading ? 'Preparing preview...' : 'Preview & checkout'}
            </button>
          )}

          <p>Prices and totals are provided by Twiggy.</p>

        </div>

      </aside>

      {modalTab && (
        <ProfileSettingsModal
          key={`${user.id}-${modalTab}`}
          initialTab={modalTab}
          user={user}
          appSettings={appSettings}
          onUpdateAppSettings={updateAppSettings}
          onUserUpdated={setUser}
          onLogout={logout}
          onClose={() => setModalTab(null)}
        />
      )}

    </div>
  )
}

export default App
