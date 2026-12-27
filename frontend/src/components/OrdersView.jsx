import { useCallback, useEffect, useState } from 'react'
import {
  CheckCircle2,
  Clock,
  LoaderCircle,
  Package,
  RefreshCw,
  XCircle,
} from 'lucide-react'
import { api } from '../api'

const ORDER_STEPS = [
  'PLACED',
  'ACCEPTED',
  'PREPARING',
  'OUT_FOR_DELIVERY',
  'DELIVERED',
]

const ACTIVE_STATUSES = new Set([
  'PLACED',
  'ACCEPTED',
  'PREPARING',
  'OUT_FOR_DELIVERY',
])

const CANCELLABLE_STATUSES = new Set([
  'PLACED',
  'ACCEPTED',
  'PREPARING',
])

function formatStatusLabel(status) {
  return status.replace(/_/g, ' ')
}

export default function OrdersView({ highlightedOrderId = null }) {
  const [orders, setOrders] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [cancellingId, setCancellingId] = useState(null)

  const loadOrders = useCallback(async ({ silent = false } = {}) => {
    if (!silent) {
      setLoading(true)
    }
    setError('')
    try {
      const data = await api.orders()
      setOrders(data)
    } catch (err) {
      setError(err.message || 'Unable to load your orders.')
    } finally {
      if (!silent) {
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadOrders()
    }, 0)
    return () => window.clearTimeout(timer)
  }, [loadOrders])

  const hasActiveOrder = orders.some(order => ACTIVE_STATUSES.has(order.status))

  useEffect(() => {
    if (!hasActiveOrder) return undefined
    const interval = window.setInterval(() => {
      void loadOrders({ silent: true })
    }, 2500)
    return () => window.clearInterval(interval)
  }, [hasActiveOrder, loadOrders])

  async function handleCancelOrder(orderId) {
    setCancellingId(orderId)
    setError('')
    try {
      const updated = await api.cancelOrder(orderId)
      setOrders(prev => prev.map(item => (item.id === orderId ? updated : item)))
    } catch (err) {
      setError(err.message || 'Unable to cancel this order.')
    } finally {
      setCancellingId(null)
    }
  }

  return (
    <div className="workspace-view">
      <div className="workspace-header">
        <div>
          <h1>Orders &amp; Live Tracking</h1>
          <p>
            Active orders automatically progress from Placed through Delivered.
          </p>
        </div>

        <button
          type="button"
          className="secondary-button"
          onClick={() => void loadOrders()}
          disabled={loading}
        >
          <RefreshCw size={15} className={loading ? 'loading-icon' : ''} />
          <span>Refresh</span>
        </button>
      </div>

      {error && (
        <div className="form-alert form-alert-error" role="alert">
          {error}
        </div>
      )}

      {loading && orders.length === 0 ? (
        <div className="workspace-empty">
          <LoaderCircle size={24} className="loading-icon" />
          <p>Loading your order history...</p>
        </div>
      ) : orders.length === 0 ? (
        <div className="workspace-empty">
          <Package size={28} />
          <p>You have not placed any orders yet.</p>
        </div>
      ) : (
        <div className="orders-list">
          {orders.map(order => {
            const currentStepIndex = ORDER_STEPS.indexOf(order.status)
            const isCancelled = order.status === 'CANCELLED'
            const isHighlighted = highlightedOrderId === order.id

            return (
              <article
                key={order.id}
                className={`order-card ${isHighlighted ? 'order-card-highlighted' : ''}`}
              >
                <div className="order-card-header">
                  <div>
                    <span className="order-id">Order #{order.id.slice(0, 8)}</span>
                    <span className="order-timestamp">
                      {new Date(order.created_at).toLocaleString('en-IN')}
                    </span>
                  </div>

                  <span
                    className={`status-pill ${
                      isCancelled
                        ? 'status-closed'
                        : order.status === 'DELIVERED'
                          ? 'status-open'
                          : 'status-active'
                    }`}
                  >
                    {order.status}
                  </span>
                </div>

                {!isCancelled ? (
                  <ol className="order-stepper" aria-label="Order progress">
                    {ORDER_STEPS.map((step, index) => {
                      const completed = currentStepIndex >= index
                      const current = currentStepIndex === index
                      return (
                        <li
                          key={step}
                          className={`order-step ${
                            completed ? 'step-done' : ''
                          } ${current ? 'step-current' : ''}`}
                        >
                          <span className="step-dot">
                            {completed ? <CheckCircle2 size={13} /> : <Clock size={12} />}
                          </span>
                          <span className="step-label">{formatStatusLabel(step)}</span>
                        </li>
                      )
                    })}
                  </ol>
                ) : (
                  <div className="order-cancelled-banner">
                    <XCircle size={15} />
                    <span>This order was cancelled.</span>
                  </div>
                )}

                <ul className="order-items-list">
                  {order.items.map((item, idx) => (
                    <li key={`${item.dish_id}-${idx}`}>
                      <span>
                        {item.quantity} × {item.dish_name}
                      </span>
                      <strong>₹{item.line_total.toLocaleString('en-IN')}</strong>
                    </li>
                  ))}
                </ul>

                <div className="order-card-footer">
                  <div className="order-meta-summary">
                    <span>Delivering to: {order.delivery_address}</span>
                    <span>Estimated delivery: {order.eta_minutes} minutes</span>
                  </div>

                  <div className="order-footer-right">
                    <strong className="order-total">
                      ₹{order.total.toLocaleString('en-IN')}
                    </strong>

                    {CANCELLABLE_STATUSES.has(order.status) && (
                      <button
                        type="button"
                        className="danger-button"
                        disabled={cancellingId === order.id}
                        onClick={() => void handleCancelOrder(order.id)}
                      >
                        {cancellingId === order.id ? 'Cancelling...' : 'Cancel order'}
                      </button>
                    )}
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
