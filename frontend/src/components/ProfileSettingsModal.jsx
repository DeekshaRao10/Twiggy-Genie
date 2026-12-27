import { useState } from 'react'
import {
  Check,
  KeyRound,
  Leaf,
  LoaderCircle,
  LogOut,
  MapPin,
  Shield,
  Sliders,
  User,
  Volume2,
  X,
} from 'lucide-react'
import { api } from '../api'

const CITY_COORDINATES = {
  Bengaluru: { latitude: 12.9716, longitude: 77.5946 },
  Mumbai: { latitude: 19.076, longitude: 72.8777 },
  Delhi: { latitude: 28.6139, longitude: 77.209 },
  Hyderabad: { latitude: 17.385, longitude: 78.4867 },
  Chennai: { latitude: 13.0827, longitude: 80.2707 },
  Pune: { latitude: 18.5204, longitude: 73.8567 },
}

const COMMON_ALLERGENS = [
  'peanut',
  'dairy',
  'gluten',
  'soy',
  'egg',
  'shellfish',
  'tree_nut',
]

export default function ProfileSettingsModal({
  initialTab = 'profile',
  user,
  appSettings,
  onUpdateAppSettings,
  onUserUpdated,
  onLogout,
  onClose,
}) {
  const [activeTab, setActiveTab] = useState(initialTab)
  const [settingsSection, setSettingsSection] = useState('account')

  // Edit Profile form state
  const [displayName, setDisplayName] = useState(user.display_name || '')
  const [email, setEmail] = useState(user.email || '')
  const [city, setCity] = useState(user.city || '')
  const [deliveryAddress, setDeliveryAddress] = useState(user.delivery_address || '')
  const [latitude, setLatitude] = useState(
    user.latitude !== null && user.latitude !== undefined ? String(user.latitude) : ''
  )
  const [longitude, setLongitude] = useState(
    user.longitude !== null && user.longitude !== undefined ? String(user.longitude) : ''
  )
  const [diet, setDiet] = useState(user.diet || 'veg')
  const [allergens, setAllergens] = useState(user.allergens || [])
  const [allergenInput, setAllergenInput] = useState('')
  const [budget, setBudget] = useState(String(user.budget ?? 500))

  const [savingProfile, setSavingProfile] = useState(false)
  const [profileError, setProfileError] = useState('')
  const [profileSuccess, setProfileSuccess] = useState('')

  // Change Password state
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [savingPassword, setSavingPassword] = useState(false)
  const [passwordError, setPasswordError] = useState('')
  const [passwordSuccess, setPasswordSuccess] = useState('')

  function resetProfileForm() {
    setDisplayName(user.display_name || '')
    setEmail(user.email || '')
    setCity(user.city || '')
    setDeliveryAddress(user.delivery_address || '')
    setLatitude(
      user.latitude !== null && user.latitude !== undefined ? String(user.latitude) : ''
    )
    setLongitude(
      user.longitude !== null && user.longitude !== undefined ? String(user.longitude) : ''
    )
    setDiet(user.diet || 'veg')
    setAllergens(user.allergens || [])
    setAllergenInput('')
    setBudget(String(user.budget ?? 500))
    setProfileError('')
    setProfileSuccess('')
  }

  function addAllergen(rawValue) {
    const cleaned = rawValue.trim().toLowerCase()
    if (!cleaned) return
    if (!allergens.includes(cleaned)) {
      setAllergens(prev => [...prev, cleaned])
    }
    setAllergenInput('')
  }

  function removeAllergen(item) {
    setAllergens(prev => prev.filter(entry => entry !== item))
  }

  function togglePresetAllergen(item) {
    if (allergens.includes(item)) {
      removeAllergen(item)
    } else {
      setAllergens(prev => [...prev, item])
    }
  }

  function applyCityCoordinates(selectedCity) {
    setCity(selectedCity)
    const coords = CITY_COORDINATES[selectedCity]
    if (coords) {
      setLatitude(String(coords.latitude))
      setLongitude(String(coords.longitude))
    }
  }

  async function saveProfileFields(e) {
    e.preventDefault()
    setProfileError('')
    setProfileSuccess('')

    const cleanName = displayName.trim()
    const cleanEmail = email.trim().toLowerCase()
    if (!cleanName) {
      setProfileError('Full name is required.')
      return
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setProfileError('Please enter a valid email address.')
      return
    }

    const parsedBudget = Number(budget)
    if (!Number.isInteger(parsedBudget) || parsedBudget < 1 || parsedBudget > 100000) {
      setProfileError('Default budget must be a whole number between ₹1 and ₹1,00,000.')
      return
    }

    let parsedLat = null
    let parsedLng = null
    if (latitude.trim() !== '') {
      parsedLat = Number(latitude)
      if (!Number.isFinite(parsedLat) || parsedLat < -90 || parsedLat > 90) {
        setProfileError('Latitude must be between -90 and 90.')
        return
      }
    }
    if (longitude.trim() !== '') {
      parsedLng = Number(longitude)
      if (!Number.isFinite(parsedLng) || parsedLng < -180 || parsedLng > 180) {
        setProfileError('Longitude must be between -180 and 180.')
        return
      }
    }

    setSavingProfile(true)
    try {
      const updated = await api.updateProfile({
        display_name: cleanName,
        email: cleanEmail,
        city: city.trim() || null,
        delivery_address: deliveryAddress.trim() || null,
        latitude: parsedLat,
        longitude: parsedLng,
        diet,
        allergens,
        budget: parsedBudget,
      })
      onUserUpdated(updated)
      setProfileSuccess('Profile and food preferences saved.')
    } catch (err) {
      setProfileError(err.message || 'Unable to save profile.')
    } finally {
      setSavingProfile(false)
    }
  }

  async function saveFoodPreferences(e) {
    e.preventDefault()
    setProfileError('')
    setProfileSuccess('')

    const parsedBudget = Number(budget)
    if (!Number.isInteger(parsedBudget) || parsedBudget < 1 || parsedBudget > 100000) {
      setProfileError('Default budget must be a whole number between ₹1 and ₹1,00,000.')
      return
    }

    setSavingProfile(true)
    try {
      const updated = await api.updateProfile({
        diet,
        allergens,
        budget: parsedBudget,
      })
      onUserUpdated(updated)
      setProfileSuccess('Food preferences saved.')
    } catch (err) {
      setProfileError(err.message || 'Unable to save food preferences.')
    } finally {
      setSavingProfile(false)
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault()
    setPasswordError('')
    setPasswordSuccess('')

    if (newPassword.length < 8) {
      setPasswordError('New password must be at least 8 characters.')
      return
    }
    if (newPassword !== confirmPassword) {
      setPasswordError('New passwords do not match.')
      return
    }

    setSavingPassword(true)
    try {
      const result = await api.changePassword(currentPassword, newPassword)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setPasswordSuccess(result?.message || 'Password updated successfully.')
    } catch (err) {
      setPasswordError(err.message || 'Unable to change password.')
    } finally {
      setSavingPassword(false)
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={activeTab === 'profile' ? 'Edit Profile' : 'Settings'}
    >
      <div className="modal-card">
        <header className="modal-header">
          <div className="modal-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'profile'}
              className={`modal-tab ${activeTab === 'profile' ? 'active' : ''}`}
              onClick={() => {
                setActiveTab('profile')
                setProfileError('')
                setProfileSuccess('')
              }}
            >
              <User size={16} />
              <span>Edit Profile</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'settings'}
              className={`modal-tab ${activeTab === 'settings' ? 'active' : ''}`}
              onClick={() => {
                setActiveTab('settings')
                setProfileError('')
                setProfileSuccess('')
              }}
            >
              <Sliders size={16} />
              <span>Settings</span>
            </button>
          </div>

          <button
            type="button"
            className="icon-button"
            aria-label="Close modal"
            onClick={onClose}
          >
            <X size={18} />
          </button>
        </header>

        <div className="modal-body">
          {activeTab === 'profile' ? (
            <form className="modal-form" onSubmit={saveProfileFields}>
              <div className="form-grid-two">
                <label className="form-field">
                  <span>Full name</span>
                  <input
                    type="text"
                    value={displayName}
                    onChange={e => setDisplayName(e.target.value)}
                    placeholder="Your full name"
                    required
                  />
                </label>

                <label className="form-field">
                  <span>Email address</span>
                  <input
                    type="email"
                    value={email}
                    onChange={e => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    required
                  />
                </label>
              </div>

              <div className="form-grid-two">
                <label className="form-field">
                  <span>City</span>
                  <input
                    type="text"
                    value={city}
                    onChange={e => setCity(e.target.value)}
                    placeholder="e.g. Bengaluru"
                    list="twiggy-city-list"
                  />
                  <datalist id="twiggy-city-list">
                    {Object.keys(CITY_COORDINATES).map(name => (
                      <option key={name} value={name} />
                    ))}
                  </datalist>
                </label>

                <label className="form-field">
                  <span>Default ordering budget (₹)</span>
                  <input
                    type="number"
                    min={1}
                    max={100000}
                    step={1}
                    value={budget}
                    onChange={e => setBudget(e.target.value)}
                    required
                  />
                </label>
              </div>

              <div className="city-preset-row">
                <span>Quick city coordinates:</span>
                {Object.keys(CITY_COORDINATES).map(cityName => (
                  <button
                    key={cityName}
                    type="button"
                    className={`chip-button ${city === cityName ? 'chip-active' : ''}`}
                    onClick={() => applyCityCoordinates(cityName)}
                  >
                    <MapPin size={12} />
                    {cityName}
                  </button>
                ))}
              </div>

              <label className="form-field">
                <span>Delivery address</span>
                <textarea
                  rows={2}
                  value={deliveryAddress}
                  onChange={e => setDeliveryAddress(e.target.value)}
                  placeholder="House/Flat, Street, Area, Landmark"
                />
              </label>

              <div className="form-grid-two">
                <label className="form-field">
                  <span>Latitude</span>
                  <input
                    type="number"
                    step="any"
                    value={latitude}
                    onChange={e => setLatitude(e.target.value)}
                    placeholder="e.g. 12.9716"
                  />
                </label>

                <label className="form-field">
                  <span>Longitude</span>
                  <input
                    type="number"
                    step="any"
                    value={longitude}
                    onChange={e => setLongitude(e.target.value)}
                    placeholder="e.g. 77.5946"
                  />
                </label>
              </div>

              <label className="form-field">
                <span>Food preference</span>
                <select value={diet} onChange={e => setDiet(e.target.value)}>
                  <option value="veg">Vegetarian</option>
                  <option value="jain">Jain</option>
                  <option value="eggetarian">Eggetarian</option>
                  <option value="nonveg">Non-Vegetarian</option>
                </select>
              </label>

              <div className="form-field">
                <span>Allergies &amp; food restrictions</span>
                <div className="chip-row">
                  {COMMON_ALLERGENS.map(item => (
                    <button
                      key={item}
                      type="button"
                      className={`chip-button ${
                        allergens.includes(item) ? 'chip-selected' : ''
                      }`}
                      onClick={() => togglePresetAllergen(item)}
                    >
                      {item.replace('_', ' ')}
                    </button>
                  ))}
                </div>

                <div className="allergen-input-row">
                  <input
                    type="text"
                    value={allergenInput}
                    onChange={e => setAllergenInput(e.target.value)}
                    placeholder="Add custom allergy (e.g. sesame)"
                    onKeyDown={e => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        addAllergen(allergenInput)
                      }
                    }}
                  />
                  <button
                    type="button"
                    className="secondary-button"
                    onClick={() => addAllergen(allergenInput)}
                  >
                    Add
                  </button>
                </div>

                {allergens.length > 0 && (
                  <div className="active-allergens">
                    {allergens.map(item => (
                      <span className="allergen-tag" key={item}>
                        {item}
                        <button
                          type="button"
                          aria-label={`Remove ${item}`}
                          onClick={() => removeAllergen(item)}
                        >
                          ×
                        </button>
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {profileError && (
                <div className="form-alert form-alert-error" role="alert">
                  {profileError}
                </div>
              )}

              {profileSuccess && (
                <div className="form-alert form-alert-success" role="status">
                  {profileSuccess}
                </div>
              )}

              <div className="modal-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => {
                    resetProfileForm()
                    onClose()
                  }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="primary-button"
                  disabled={savingProfile}
                >
                  {savingProfile
                    ? <LoaderCircle size={15} className="loading-icon" />
                    : <Check size={15} />}
                  <span>{savingProfile ? 'Saving...' : 'Save profile'}</span>
                </button>
              </div>
            </form>
          ) : (
            <div className="settings-layout">
              <nav className="settings-nav" aria-label="Settings sections">
                <button
                  type="button"
                  className={settingsSection === 'account' ? 'active' : ''}
                  onClick={() => setSettingsSection('account')}
                >
                  <User size={15} />
                  <span>Account</span>
                </button>
                <button
                  type="button"
                  className={settingsSection === 'food' ? 'active' : ''}
                  onClick={() => setSettingsSection('food')}
                >
                  <Leaf size={15} />
                  <span>Food Preferences</span>
                </button>
                <button
                  type="button"
                  className={settingsSection === 'app' ? 'active' : ''}
                  onClick={() => setSettingsSection('app')}
                >
                  <Volume2 size={15} />
                  <span>Application</span>
                </button>
                <button
                  type="button"
                  className={settingsSection === 'security' ? 'active' : ''}
                  onClick={() => setSettingsSection('security')}
                >
                  <Shield size={15} />
                  <span>Privacy &amp; Security</span>
                </button>
              </nav>

              <div className="settings-content">
                {settingsSection === 'account' && (
                  <div className="settings-panel">
                    <h3>Account Settings</h3>
                    <div className="info-summary-card">
                      <div>
                        <span>Name</span>
                        <strong>{user.display_name || 'Not set'}</strong>
                      </div>
                      <div>
                        <span>Email</span>
                        <strong>{user.email}</strong>
                      </div>
                      <div>
                        <span>City</span>
                        <strong>{user.city || 'Not set'}</strong>
                      </div>
                      <div>
                        <span>Delivery address</span>
                        <strong>{user.delivery_address || 'Not set'}</strong>
                      </div>
                    </div>

                    <div className="settings-inline-actions">
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={() => setActiveTab('profile')}
                      >
                        Edit profile details
                      </button>
                    </div>

                    <form className="password-form" onSubmit={handleChangePassword}>
                      <h4>
                        <KeyRound size={15} />
                        Change password
                      </h4>
                      <label className="form-field">
                        <span>Current password</span>
                        <input
                          type="password"
                          value={currentPassword}
                          onChange={e => setCurrentPassword(e.target.value)}
                          autoComplete="current-password"
                          required
                        />
                      </label>
                      <label className="form-field">
                        <span>New password (min 8 characters)</span>
                        <input
                          type="password"
                          minLength={8}
                          value={newPassword}
                          onChange={e => setNewPassword(e.target.value)}
                          autoComplete="new-password"
                          required
                        />
                      </label>
                      <label className="form-field">
                        <span>Confirm new password</span>
                        <input
                          type="password"
                          minLength={8}
                          value={confirmPassword}
                          onChange={e => setConfirmPassword(e.target.value)}
                          autoComplete="new-password"
                          required
                        />
                      </label>

                      {passwordError && (
                        <div className="form-alert form-alert-error" role="alert">
                          {passwordError}
                        </div>
                      )}
                      {passwordSuccess && (
                        <div className="form-alert form-alert-success" role="status">
                          {passwordSuccess}
                        </div>
                      )}

                      <button
                        type="submit"
                        className="primary-button"
                        disabled={savingPassword}
                      >
                        {savingPassword ? 'Updating...' : 'Update password'}
                      </button>
                    </form>
                  </div>
                )}

                {settingsSection === 'food' && (
                  <form className="settings-panel modal-form" onSubmit={saveFoodPreferences}>
                    <h3>Food Preferences</h3>
                    <p className="settings-hint">
                      Enforced on the backend for restaurant discovery, menus, cart additions, and Gemini ordering.
                    </p>

                    <label className="form-field">
                      <span>Dietary preference</span>
                      <select value={diet} onChange={e => setDiet(e.target.value)}>
                        <option value="veg">Vegetarian</option>
                        <option value="jain">Jain</option>
                        <option value="eggetarian">Eggetarian</option>
                        <option value="nonveg">Non-Vegetarian</option>
                      </select>
                    </label>

                    <label className="form-field">
                      <span>Default ordering budget (₹)</span>
                      <input
                        type="number"
                        min={1}
                        max={100000}
                        step={1}
                        value={budget}
                        onChange={e => setBudget(e.target.value)}
                        required
                      />
                    </label>

                    <div className="form-field">
                      <span>Allergies &amp; restrictions</span>
                      <div className="chip-row">
                        {COMMON_ALLERGENS.map(item => (
                          <button
                            key={item}
                            type="button"
                            className={`chip-button ${
                              allergens.includes(item) ? 'chip-selected' : ''
                            }`}
                            onClick={() => togglePresetAllergen(item)}
                          >
                            {item.replace('_', ' ')}
                          </button>
                        ))}
                      </div>
                      <div className="allergen-input-row">
                        <input
                          type="text"
                          value={allergenInput}
                          onChange={e => setAllergenInput(e.target.value)}
                          placeholder="Add allergy"
                          onKeyDown={e => {
                            if (e.key === 'Enter') {
                              e.preventDefault()
                              addAllergen(allergenInput)
                            }
                          }}
                        />
                        <button
                          type="button"
                          className="secondary-button"
                          onClick={() => addAllergen(allergenInput)}
                        >
                          Add
                        </button>
                      </div>
                      {allergens.length > 0 && (
                        <div className="active-allergens">
                          {allergens.map(item => (
                            <span className="allergen-tag" key={item}>
                              {item}
                              <button
                                type="button"
                                aria-label={`Remove ${item}`}
                                onClick={() => removeAllergen(item)}
                              >
                                ×
                              </button>
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    {profileError && (
                      <div className="form-alert form-alert-error" role="alert">
                        {profileError}
                      </div>
                    )}
                    {profileSuccess && (
                      <div className="form-alert form-alert-success" role="status">
                        {profileSuccess}
                      </div>
                    )}

                    <div className="modal-actions">
                      <button
                        type="submit"
                        className="primary-button"
                        disabled={savingProfile}
                      >
                        {savingProfile ? 'Saving...' : 'Save food preferences'}
                      </button>
                    </div>
                  </form>
                )}

                {settingsSection === 'app' && (
                  <div className="settings-panel">
                    <h3>Application Preferences</h3>
                    <p className="settings-hint">
                      Saved per authenticated account in this browser.
                    </p>

                    <div className="preference-row">
                      <div>
                        <strong>Theme</strong>
                        <span>Switch between warm light and dark surfaces.</span>
                      </div>
                      <select
                        aria-label="Theme"
                        value={appSettings.theme}
                        onChange={e =>
                          onUpdateAppSettings({
                            ...appSettings,
                            theme: e.target.value,
                          })
                        }
                      >
                        <option value="light">Light</option>
                        <option value="dark">Dark</option>
                      </select>
                    </div>

                    <label className="preference-row">
                      <div>
                        <strong>Voice input (Web Speech API)</strong>
                        <span>Show the microphone dictation control in chat.</span>
                      </div>
                      <input
                        type="checkbox"
                        checked={appSettings.voiceInputEnabled}
                        onChange={e =>
                          onUpdateAppSettings({
                            ...appSettings,
                            voiceInputEnabled: e.target.checked,
                          })
                        }
                      />
                    </label>

                    <label className="preference-row">
                      <div>
                        <strong>Auto-read assistant responses</strong>
                        <span>Automatically speak new Twiggy replies aloud using browser TTS.</span>
                      </div>
                      <input
                        type="checkbox"
                        checked={appSettings.autoSpeakResponses}
                        onChange={e =>
                          onUpdateAppSettings({
                            ...appSettings,
                            autoSpeakResponses: e.target.checked,
                          })
                        }
                      />
                    </label>
                  </div>
                )}

                {settingsSection === 'security' && (
                  <div className="settings-panel">
                    <h3>Privacy &amp; Security</h3>
                    <div className="info-summary-card">
                      <div>
                        <span>Session authentication</span>
                        <strong>Bearer JWT (session-scoped)</strong>
                      </div>
                      <div>
                        <span>Backend guardrails</span>
                        <strong>Diet, allergen, budget &amp; confirmation enforced server-side</strong>
                      </div>
                      <div>
                        <span>High-value protection</span>
                        <strong>Extra confirmation required above ₹2,000</strong>
                      </div>
                      <div>
                        <span>Credential handling</span>
                        <strong>Passwords and API keys are never exposed in UI</strong>
                      </div>
                    </div>

                    <div className="settings-inline-actions">
                      <button
                        type="button"
                        className="danger-button"
                        onClick={onLogout}
                      >
                        <LogOut size={15} />
                        <span>Log out securely</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
