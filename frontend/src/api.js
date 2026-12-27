const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '')

async function request(endpoint, options = {}) {
  const token = sessionStorage.getItem('twiggy_token')

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  })

  if (response.status === 204) return null

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(data.detail || 'Something went wrong.')
  }

  return data
}

export const api = {
  // AUTHENTICATION
  login: (email, password) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  register: (email, password, display_name) =>
    request('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, display_name }),
    }),

  me: () => request('/auth/me'),

  updateProfile: (profile) =>
    request('/users/me', {
      method: 'PATCH',
      body: JSON.stringify(profile),
    }),

  changePassword: (current_password, new_password) =>
    request('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password, new_password }),
    }),

  // CONVERSATIONS
  conversations: (userId) =>
    request(`/conversations/user/${userId}`),

  createConversation: (userId, title) =>
    request('/conversations/', {
      method: 'POST',
      body: JSON.stringify({
        user_id: userId,
        title,
      }),
    }),

  messages: (conversationId) =>
    request(`/conversations/${conversationId}/messages`),

  deleteConversation: (id) =>
    request(`/conversations/${id}`, {
      method: 'DELETE',
    }),

  // BRANCH CONVERSATION
  branchConversation: (conversationId, throughMessageId, title) =>
    request(`/conversations/${conversationId}/branch`, {
      method: 'POST',
      body: JSON.stringify({
        through_message_id: throughMessageId,
        title,
      }),
    }),

  // RESTAURANTS & MENU
  restaurants: (params = {}) => {
    const query = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') {
        query.set(key, String(value))
      }
    })
    const qs = query.toString()
    return request(`/restaurants${qs ? `?${qs}` : ''}`)
  },

  menu: (restaurantId, budget = null) =>
    request(
      `/restaurants/${encodeURIComponent(restaurantId)}/menu${
        budget !== null && budget !== '' ? `?budget=${encodeURIComponent(budget)}` : ''
      }`
    ),

  // CART
  cart: () => request('/cart'),

  addToCart: (dishId, quantity = 1) =>
    request('/cart/items', {
      method: 'POST',
      body: JSON.stringify({ dish_id: dishId, quantity }),
    }),

  removeFromCart: (dishId, quantity = null) =>
    request(`/cart/items/${encodeURIComponent(dishId)}`, {
      method: 'DELETE',
      ...(quantity !== null ? { body: JSON.stringify({ quantity }) } : {}),
    }),

  // ORDERS
  previewOrder: () =>
    request('/orders/preview', {
      method: 'POST',
    }),

  verifyOrder: (confirmationId) =>
    request('/orders/verify', {
      method: 'POST',
      body: JSON.stringify({
        confirmation_id: confirmationId,
      }),
    }),

  confirmAdditionalOrder: (confirmationId, acknowledgedTotal) =>
    request('/orders/confirm-additional', {
      method: 'POST',
      body: JSON.stringify({
        confirmation_id: confirmationId,
        acknowledged_total: acknowledgedTotal,
      }),
    }),

  placeOrder: (confirmationId, additionalConfirmationId = null) =>
    request('/orders', {
      method: 'POST',
      body: JSON.stringify({
        confirmation_id: confirmationId,
        additional_confirmation_id: additionalConfirmationId,
      }),
    }),

  orders: () => request('/orders'),

  trackOrder: (orderId) =>
    request(`/orders/${encodeURIComponent(orderId)}`),

  cancelOrder: (orderId) =>
    request(`/orders/${encodeURIComponent(orderId)}/cancel`, {
      method: 'POST',
    }),

  // NORMAL CHAT
  chat: (conversationId, message) =>
    request('/agent/chat', {
      method: 'POST',
      body: JSON.stringify({
        conversation_id: conversationId,
        message,
      }),
    }),

  // STREAMING CHAT WITH FILE ATTACHMENTS
  streamChat: async (
    conversationId,
    message,
    onChunk,
    files = []
  ) => {
    const token = sessionStorage.getItem('twiggy_token')

    const formData = new FormData()

    formData.append('conversation_id', conversationId)
    formData.append('message', message)

    files.forEach((file) => {
      formData.append('files', file)
    })

    const response = await fetch(`${API_BASE}/agent/chat/stream`, {
      method: 'POST',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: formData,
    })

    if (!response.ok) {
      const error = await response.json().catch(() => ({}))

      throw new Error(
        error.detail || 'Unable to generate response.'
      )
    }

    if (!response.body) {
      throw new Error(
        'Streaming is not supported by this browser.'
      )
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()

    let completeResponse = ''

    try {
      while (true) {
        const { value, done } = await reader.read()

        if (done) break

        const chunk = decoder.decode(value, { stream: true })

        if (chunk) {
          completeResponse += chunk
          onChunk(chunk)
        }
      }

      const remaining = decoder.decode()

      if (remaining) {
        completeResponse += remaining
        onChunk(remaining)
      }

      return completeResponse
    } finally {
      reader.releaseLock()
    }
  },
}