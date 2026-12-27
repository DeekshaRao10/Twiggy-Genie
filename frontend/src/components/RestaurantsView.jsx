import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Clock,
  Leaf,
  LoaderCircle,
  Plus,
  Search,
  Star,
  Store,
} from 'lucide-react'
import { api } from '../api'

const SUPPORTED_CITIES = [
  'Bengaluru',
  'Mumbai',
  'Delhi',
  'Hyderabad',
  'Chennai',
  'Pune',
]

const CITY_ALIAS_MAP = {
  bangalore: 'Bengaluru',
  banglore: 'Bengaluru',
  bengalooru: 'Bengaluru',
  blr: 'Bengaluru',
  bombay: 'Mumbai',
  'new delhi': 'Delhi',
  madras: 'Chennai',
  poona: 'Pune',
  hyd: 'Hyderabad',
}

function normalizeInitialCity(rawCity) {
  if (!rawCity) return ''
  const cleaned = rawCity.trim()
  if (!cleaned) return ''
  const alias = CITY_ALIAS_MAP[cleaned.toLowerCase()]
  if (alias) return alias
  const exact = SUPPORTED_CITIES.find(
    item => item.toLowerCase() === cleaned.toLowerCase()
  )
  return exact || cleaned
}

export default function RestaurantsView({
  user,
  onCartUpdated,
  onOpenCart,
}) {
  const initialCity = normalizeInitialCity(user.city)
  const [restaurants, setRestaurants] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Filters
  const [searchText, setSearchText] = useState('')
  const [cityFilter, setCityFilter] = useState(initialCity)
  const [cuisineFilter, setCuisineFilter] = useState('')
  const [dietFilter, setDietFilter] = useState('')
  const [budgetFilter, setBudgetFilter] = useState('')
  const [ratingFilter, setRatingFilter] = useState('')
  const [maxEtaFilter, setMaxEtaFilter] = useState('')
  const [availabilityFilter, setAvailabilityFilter] = useState('all')

  // Selected restaurant menu
  const [selectedRestaurant, setSelectedRestaurant] = useState(null)
  const [menuDishes, setMenuDishes] = useState([])
  const [menuLoading, setMenuLoading] = useState(false)
  const [menuError, setMenuError] = useState('')
  const [addingDishId, setAddingDishId] = useState(null)
  const [cartNotice, setCartNotice] = useState('')

  const fetchRestaurants = useCallback(async (filters) => {
    setLoading(true)
    setError('')
    try {
      const params = {
        city: filters.city.trim() || undefined,
        cuisine: filters.cuisine.trim() || undefined,
        diet: filters.diet || undefined,
        budget: filters.budget ? Number(filters.budget) : undefined,
        rating: filters.rating ? Number(filters.rating) : undefined,
        max_eta: filters.maxEta ? Number(filters.maxEta) : undefined,
        available:
          filters.availability === 'open'
            ? true
            : filters.availability === 'closed'
              ? false
              : undefined,
      }
      const data = await api.restaurants(params)
      setRestaurants(data)
    } catch (err) {
      setError(err.message || 'Unable to load restaurants.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchRestaurants({
        city: initialCity,
        cuisine: '',
        diet: '',
        budget: '',
        rating: '',
        maxEta: '',
        availability: 'all',
      })
    }, 0)
    return () => window.clearTimeout(timer)
  }, [fetchRestaurants, initialCity, user.diet, user.budget, user.allergens, user.latitude, user.longitude])

  function currentFilters(overrides = {}) {
    return {
      city: cityFilter,
      cuisine: cuisineFilter,
      diet: dietFilter,
      budget: budgetFilter,
      rating: ratingFilter,
      maxEta: maxEtaFilter,
      availability: availabilityFilter,
      ...overrides,
    }
  }

  async function handleFilterSubmit(e) {
    e.preventDefault()
    await fetchRestaurants(currentFilters())
  }

  async function handleResetFilters() {
    setSearchText('')
    setCityFilter(initialCity)
    setCuisineFilter('')
    setDietFilter('')
    setBudgetFilter('')
    setRatingFilter('')
    setMaxEtaFilter('')
    setAvailabilityFilter('all')
    await fetchRestaurants({
      city: initialCity,
      cuisine: '',
      diet: '',
      budget: '',
      rating: '',
      maxEta: '',
      availability: 'all',
    })
  }

  async function openMenu(restaurant) {
    setSelectedRestaurant(restaurant)
    setMenuLoading(true)
    setMenuError('')
    setCartNotice('')
    try {
      const dishes = await api.menu(
        restaurant.id,
        budgetFilter ? Number(budgetFilter) : null
      )
      setMenuDishes(dishes)
    } catch (err) {
      setMenuError(err.message || 'Unable to load menu.')
      setMenuDishes([])
    } finally {
      setMenuLoading(false)
    }
  }

  async function handleAddDish(dish) {
    setAddingDishId(dish.id)
    setMenuError('')
    setCartNotice('')
    try {
      const updatedCart = await api.addToCart(dish.id, 1)
      onCartUpdated(updatedCart)
      setCartNotice(`Added ${dish.name} to your cart.`)
    } catch (err) {
      setMenuError(err.message || 'Unable to add dish to cart.')
    } finally {
      setAddingDishId(null)
    }
  }

  const visibleRestaurants = useMemo(() => {
    const query = searchText.trim().toLowerCase()
    if (!query) return restaurants
    return restaurants.filter(item =>
      item.name.toLowerCase().includes(query) ||
      item.cuisine.toLowerCase().includes(query) ||
      item.city.toLowerCase().includes(query)
    )
  }, [restaurants, searchText])

  return (
    <div className="workspace-view">
      <div className="workspace-header">
        <div>
          <h1>Discover Restaurants</h1>
          <p>
            Filtered automatically for your profile: <strong>{user.diet}</strong>
            {user.allergens?.length ? ` · No ${user.allergens.join(', ')}` : ''}
            {` · Max ₹${user.budget}`}
          </p>
        </div>
      </div>

      <form className="filter-bar" onSubmit={handleFilterSubmit}>
        <label className="filter-input">
          <Search size={15} />
          <input
            type="text"
            value={searchText}
            onChange={e => setSearchText(e.target.value)}
            placeholder="Search name or cuisine..."
            aria-label="Search restaurants"
          />
        </label>

        <select
          aria-label="Filter by city"
          value={cityFilter}
          onChange={e => {
            const nextCity = e.target.value
            setCityFilter(nextCity)
            void fetchRestaurants(currentFilters({ city: nextCity }))
          }}
        >
          <option value="">All cities</option>
          {SUPPORTED_CITIES.map(cityName => (
            <option key={cityName} value={cityName}>
              {cityName}
            </option>
          ))}
          {cityFilter && !SUPPORTED_CITIES.includes(cityFilter) && (
            <option value={cityFilter}>{cityFilter}</option>
          )}
        </select>

        <input
          type="text"
          value={cuisineFilter}
          onChange={e => setCuisineFilter(e.target.value)}
          placeholder="Cuisine (e.g. South Indian)"
          aria-label="Filter by cuisine"
        />

        <select
          aria-label="Filter by diet"
          value={dietFilter}
          onChange={e => {
            const nextDiet = e.target.value
            setDietFilter(nextDiet)
            void fetchRestaurants(currentFilters({ diet: nextDiet }))
          }}
        >
          <option value="">Diet (Profile: {user.diet})</option>
          <option value="veg">Veg</option>
          <option value="jain">Jain</option>
          <option value="eggetarian">Eggetarian</option>
          <option value="nonveg">Non-veg</option>
        </select>

        <input
          type="number"
          min={1}
          value={budgetFilter}
          onChange={e => setBudgetFilter(e.target.value)}
          placeholder="Max price ₹"
          aria-label="Filter by max price"
        />

        <select
          aria-label="Filter by minimum rating"
          value={ratingFilter}
          onChange={e => {
            const nextRating = e.target.value
            setRatingFilter(nextRating)
            void fetchRestaurants(currentFilters({ rating: nextRating }))
          }}
        >
          <option value="">Any rating</option>
          <option value="3.5">3.5+ ★</option>
          <option value="4.0">4.0+ ★</option>
          <option value="4.5">4.5+ ★</option>
        </select>

        <input
          type="number"
          min={1}
          value={maxEtaFilter}
          onChange={e => setMaxEtaFilter(e.target.value)}
          placeholder="Max ETA (min)"
          aria-label="Filter by max ETA"
        />

        <select
          aria-label="Filter by availability"
          value={availabilityFilter}
          onChange={e => {
            const nextAvailability = e.target.value
            setAvailabilityFilter(nextAvailability)
            void fetchRestaurants(currentFilters({ availability: nextAvailability }))
          }}
        >
          <option value="all">Open &amp; Closed</option>
          <option value="open">Open only</option>
          <option value="closed">Closed only</option>
        </select>

        <div className="filter-actions">
          <button type="submit" className="primary-button">
            Apply
          </button>
          <button
            type="button"
            className="secondary-button"
            onClick={() => void handleResetFilters()}
          >
            Reset
          </button>
        </div>
      </form>

      {error && (
        <div className="form-alert form-alert-error" role="alert">
          {error}
        </div>
      )}

      <div className="commerce-split">
        <div className="restaurant-list">
          {loading ? (
            <div className="workspace-empty">
              <LoaderCircle size={24} className="loading-icon" />
              <p>Loading restaurants...</p>
            </div>
          ) : visibleRestaurants.length === 0 ? (
            <div className="workspace-empty">
              <Store size={26} />
              <p>No restaurants match those filters and your dietary/budget profile.</p>
            </div>
          ) : (
            visibleRestaurants.map(restaurant => (
              <article
                key={restaurant.id}
                className={`restaurant-card ${
                  selectedRestaurant?.id === restaurant.id ? 'selected' : ''
                }`}
              >
                <div className="restaurant-card-top">
                  <div>
                    <h3>{restaurant.name}</h3>
                    <span className="restaurant-meta">
                      {restaurant.cuisine} · {restaurant.city}
                    </span>
                  </div>
                  <span
                    className={`status-pill ${
                      restaurant.is_open ? 'status-open' : 'status-closed'
                    }`}
                  >
                    {restaurant.is_open ? 'Open' : 'Closed'}
                  </span>
                </div>

                <div className="restaurant-card-stats">
                  <span>
                    <Star size={13} />
                    {restaurant.rating.toFixed(1)}
                  </span>
                  <span>
                    <Clock size={13} />
                    {restaurant.eta_minutes ?? '—'} min ETA
                  </span>
                  <span>{'₹'.repeat(Math.max(1, Math.min(4, restaurant.price_band || 1)))}</span>
                </div>

                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => void openMenu(restaurant)}
                >
                  View menu
                </button>
              </article>
            ))
          )}
        </div>

        <section className="menu-pane" aria-label="Restaurant menu">
          {!selectedRestaurant ? (
            <div className="workspace-empty">
              <Leaf size={26} />
              <p>Select a restaurant to browse dishes compatible with your profile.</p>
            </div>
          ) : (
            <>
              <header className="menu-pane-header">
                <div>
                  <h2>{selectedRestaurant.name}</h2>
                  <span>
                    {selectedRestaurant.cuisine} · {selectedRestaurant.city} · Open {selectedRestaurant.open_hours}
                  </span>
                </div>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={onOpenCart}
                >
                  Open cart
                </button>
              </header>

              {!selectedRestaurant.is_open && (
                <div className="form-alert form-alert-error" role="status">
                  This restaurant is currently closed and cannot accept orders.
                </div>
              )}

              {menuError && (
                <div className="form-alert form-alert-error" role="alert">
                  {menuError}
                </div>
              )}

              {cartNotice && (
                <div className="form-alert form-alert-success" role="status">
                  {cartNotice}
                </div>
              )}

              {menuLoading ? (
                <div className="workspace-empty">
                  <LoaderCircle size={22} className="loading-icon" />
                  <p>Loading menu...</p>
                </div>
              ) : menuDishes.length === 0 ? (
                <div className="workspace-empty">
                  <p>No dishes match your dietary, allergen, and budget constraints at this restaurant.</p>
                </div>
              ) : (
                <div className="dish-list">
                  {menuDishes.map(dish => (
                    <div className="dish-row" key={dish.id}>
                      <div className="dish-info">
                        <div className="dish-title-line">
                          <strong>{dish.name}</strong>
                          <span className={`diet-badge diet-${dish.veg_type}`}>
                            {dish.veg_type}
                          </span>
                          {dish.jain_friendly && (
                            <span className="diet-badge diet-jain">Jain</span>
                          )}
                        </div>
                        <span className="dish-details">
                          Spice {dish.spice_level}/5 · {dish.prep_minutes} min prep · ★ {dish.rating.toFixed(1)}
                          {dish.allergens?.length ? ` · Allergens: ${dish.allergens.join(', ')}` : ''}
                        </span>
                      </div>
                      <div className="dish-actions">
                        <strong>₹{dish.price.toLocaleString('en-IN')}</strong>
                        <button
                          type="button"
                          className="primary-button"
                          disabled={addingDishId === dish.id}
                          onClick={() => void handleAddDish(dish)}
                        >
                          {addingDishId === dish.id ? (
                            <LoaderCircle size={14} className="loading-icon" />
                          ) : (
                            <Plus size={14} />
                          )}
                          <span>Add</span>
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  )
}
