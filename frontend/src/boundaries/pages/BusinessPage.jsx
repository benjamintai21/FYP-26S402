import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import {
  createBusinessProduct,
  deleteBusinessItem,
  deleteBusinessProduct,
  getBusinessEventRegistrations,
  getBusinessItems,
  getBusinessOverview,
  getBusinessProducts,
  saveBusinessItem,
  updateBusinessProduct,
} from '../api';
import BusinessInsights from '../components/BusinessInsights';
import Icon from '../components/Icon';

const INITIAL = {
  services: { title: '', category: 'personal_training', description: '', price: '', schedule: '' },
  events: { title: '', description: '', dateTime: '', venue: '', capacity: 30 },
  posts: { title: '', type: 'announcement', body: '', expiresAt: '' },
  products: { title: '', type: 'partner_perk', description: '', price: '0', redeemCode: '', validUntil: '2026-12-31', locations: '' },
};

const CATALOG_TABS = new Set(['services', 'events', 'posts', 'products']);

export default function BusinessPage() {
  const { user } = useApp();
  const [resource, setResource] = useState('services');
  const [form, setForm] = useState(INITIAL.services);
  const [editing, setEditing] = useState(null);
  const [items, setItems] = useState([]);
  const [overview, setOverview] = useState({
    services: 0,
    events: 0,
    posts: 0,
    products: 0,
    challenges: 0,
    cohortMembers: 0,
  });
  const [viewingItem, setViewingItem] = useState(null);
  const [attendeesData, setAttendeesData] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const refreshOverview = useCallback(() => {
    getBusinessOverview()
      .then((res) => { if (res?.counts) setOverview(res.counts); })
      .catch(() => {});
  }, []);

  useEffect(() => {
    refreshOverview();
  }, [refreshOverview]);

  useEffect(() => {
    if (!CATALOG_TABS.has(resource)) return;
    let active = true;
    const loader = resource === 'products' ? getBusinessProducts() : getBusinessItems(resource);
    loader
      .then((data) => { if (active) setItems(data.items || []); })
      .catch((err) => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [resource]);

  const selectResource = (value) => {
    setResource(value);
    if (CATALOG_TABS.has(value)) {
      setForm(INITIAL[value]);
      setItems([]);
    }
    setEditing(null);
    setError('');
    setMessage('');
  };

  const change = (event) => setForm({ ...form, [event.target.name]: event.target.value });

  const startEditing = (item) => {
    if (resource === 'products') {
      setForm({
        title: item.title || '',
        type: item.type || 'partner_perk',
        description: item.description || '',
        price: String(item.price ?? '0'),
        redeemCode: item.content?.redeemCode || '',
        validUntil: item.content?.validUntil || '2026-12-31',
        locations: item.content?.locations || '',
      });
    } else {
      setForm(item);
    }
    setEditing(item.id);
    setError('');
    setMessage('');
  };

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    try {
      const body = { ...form };
      if (resource === 'services' || resource === 'products') body.price = Number(body.price || 0);
      if (resource === 'events') body.capacity = Number(body.capacity);
      if (resource === 'products') {
        if (editing) {
          await updateBusinessProduct(editing, body);
        } else {
          await createBusinessProduct(body);
        }
        setItems((await getBusinessProducts()).items || []);
      } else {
        await saveBusinessItem(resource, body, editing);
        setItems((await getBusinessItems(resource)).items);
      }
      setForm(INITIAL[resource]);
      setEditing(null);
      setMessage(editing ? 'Changes saved.' : 'Published successfully.');
      refreshOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const remove = async (item) => {
    if (!window.confirm(resource === 'events' ? 'Cancel this event?' : 'Remove this item?')) return;
    setError('');
    try {
      if (resource === 'products') {
        const result = await deleteBusinessProduct(item.id);
        setItems((await getBusinessProducts()).items || []);
        setMessage(result.message);
      } else {
        const result = await deleteBusinessItem(resource, item.id);
        setItems((await getBusinessItems(resource)).items);
        setMessage(result.message);
      }
      refreshOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const viewAttendees = async (eventItem) => {
    setError('');
    try {
      const data = await getBusinessEventRegistrations(eventItem.id);
      setAttendeesData(data);
    } catch (err) {
      setError(err.message);
    }
  };

  const isCatalogTab = CATALOG_TABS.has(resource);

  return (
    <main className="dashboard-container">
      {/* Partner Studio Hero Header */}
      <section className="portal-workspace-hero portal-hero-business">
        <div className="portal-workspace-hero-main">
          <div>
            <span className="portal-hero-badge business">PARTNER WORKSPACE</span>
            <h1 style={{ margin: '0.35rem 0 0.35rem', fontSize: '1.85rem', color: '#0f172a' }}>
              {user.businessName || user.name}
            </h1>
            <p className="sub-text" style={{ margin: 0, maxWidth: '620px' }}>
              Publish classes, fitness workshops, partner rewards, and challenges while monitoring k-anonymous (k &ge; 5) cohort engagement.
            </p>
          </div>
          <div className="portal-workspace-actions">
            <Link to="/profile/edit" className="btn-outline" style={{ textDecoration: 'none' }}>
              Edit Studio Profile
            </Link>
            <Link to="/marketplace" className="submit-btn" style={{ width: 'auto', textDecoration: 'none' }}>
              View Public Marketplace &rarr;
            </Link>
          </div>
        </div>
        <div className="portal-kpi-strip">
          <div className="portal-kpi-card">
            <span className="portal-kpi-label">Services &amp; Classes</span>
            <strong className="portal-kpi-value">{overview.services}</strong>
          </div>
          <div className="portal-kpi-card">
            <span className="portal-kpi-label">Events &amp; Workshops</span>
            <strong className="portal-kpi-value">{overview.events}</strong>
          </div>
          <div className="portal-kpi-card">
            <span className="portal-kpi-label">Store Perks</span>
            <strong className="portal-kpi-value">{overview.products}</strong>
          </div>
          <div className="portal-kpi-card">
            <span className="portal-kpi-label">Community Posts</span>
            <strong className="portal-kpi-value">{overview.posts}</strong>
          </div>
          <div className="portal-kpi-card">
            <span className="portal-kpi-label">Challenges</span>
            <strong className="portal-kpi-value">{overview.challenges}</strong>
          </div>
          <div className="portal-kpi-card">
            <span className="portal-kpi-label">Cohort Members</span>
            <strong className="portal-kpi-value">{overview.cohortMembers} <span style={{ fontSize: '0.78rem', fontWeight: 500, color: '#64748b' }}>/ 5 min</span></strong>
          </div>
        </div>
      </section>

      {/* Unified Portal Tabs */}
      <div className="portal-pill-tabs" role="tablist" aria-label="Business sections">
        {[
          { id: 'services', label: 'Services & Classes', icon: 'activity' },
          { id: 'events', label: 'Events & Workshops', icon: 'calendar' },
          { id: 'posts', label: 'Community Posts', icon: 'book' },
          { id: 'products', label: 'Store Perks & Programs', icon: 'trophy' },
          { id: 'challenges', label: 'Challenges & Leaderboards', icon: 'flame' },
          { id: 'analytics', label: 'Cohort Analytics', icon: 'chart' },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={resource === t.id}
            className={`portal-pill-tab ${resource === t.id ? 'active' : ''}`}
            onClick={() => selectResource(t.id)}
          >
            <Icon name={t.icon} size={15} /> {t.label}
          </button>
        ))}
      </div>

      {error && <div className="alert-error" role="alert">{error}</div>}
      {message && <div className="alert-info" role="status">{message}</div>}

      {isCatalogTab && (
        <div className="content-grid">
          <section className="card">
            <h2>{editing ? 'Edit' : 'Create'} {resource.slice(0, -1)}</h2>
            <form onSubmit={submit}>
              <div className="form-group">
                <label htmlFor="business-title">Title</label>
                <input
                  id="business-title"
                  name="title"
                  value={form.title}
                  onChange={change}
                  maxLength={resource === 'posts' ? 180 : 150}
                  required
                />
              </div>
              {resource === 'services' && (
                <>
                  <div className="form-group">
                    <label htmlFor="business-category">Category</label>
                    <select id="business-category" name="category" value={form.category} onChange={change}>
                      <option value="personal_training">Personal training</option>
                      <option value="group_class">Group class</option>
                      <option value="gym_membership">Gym membership</option>
                      <option value="wellness_program">Wellness program</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label htmlFor="business-price">Price (SGD)</label>
                    <input id="business-price" type="number" min="0" max="999999.99" step="0.01" name="price" value={form.price} onChange={change} required />
                  </div>
                  <div className="form-group">
                    <label htmlFor="business-schedule">Schedule</label>
                    <input id="business-schedule" name="schedule" maxLength={255} value={form.schedule} onChange={change} required />
                  </div>
                </>
              )}
              {resource === 'events' && (
                <>
                  <div className="form-group">
                    <label htmlFor="event-date">Date and time (local)</label>
                    <input id="event-date" name="dateTime" type="datetime-local" value={form.dateTime} onChange={change} required />
                  </div>
                  <div className="form-group">
                    <label htmlFor="event-venue">Venue</label>
                    <input id="event-venue" name="venue" maxLength={255} value={form.venue} onChange={change} required />
                  </div>
                  <div className="form-group">
                    <label htmlFor="event-capacity">Capacity</label>
                    <input id="event-capacity" type="number" min="1" max="100000" name="capacity" value={form.capacity} onChange={change} required />
                  </div>
                </>
              )}
              {resource === 'posts' && (
                <>
                  <div className="form-group">
                    <label htmlFor="post-type">Post type</label>
                    <select id="post-type" name="type" value={form.type} onChange={change}>
                      <option value="announcement">Announcement</option>
                      <option value="tip">Tip</option>
                      <option value="promotion">Promotion</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label htmlFor="post-expiry">Expiry (optional, local)</label>
                    <input id="post-expiry" name="expiresAt" type="datetime-local" value={form.expiresAt || ''} onChange={change} />
                  </div>
                </>
              )}
              {resource === 'products' && (
                <>
                  <div className="form-group">
                    <label htmlFor="prod-type">Store Offering Type</label>
                    <select id="prod-type" name="type" value={form.type} onChange={change}>
                      <option value="partner_perk">Sponsored Perk / Voucher</option>
                      <option value="partner_program">Partner Training Program</option>
                    </select>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                    <div className="form-group">
                      <label htmlFor="prod-price">Price (SGD, 0 = Free Perk)</label>
                      <input id="prod-price" type="number" min="0" max="9999" step="0.01" name="price" value={form.price} onChange={change} required />
                    </div>
                    <div className="form-group">
                      <label htmlFor="prod-valid">Valid Until</label>
                      <input id="prod-valid" name="validUntil" type="date" value={form.validUntil || ''} onChange={change} />
                    </div>
                  </div>
                  <div className="form-group">
                    <label htmlFor="prod-code">Voucher / Redeem Code (optional)</label>
                    <input id="prod-code" name="redeemCode" maxLength={40} value={form.redeemCode || ''} onChange={change} placeholder="e.g. H360-APEX20" />
                  </div>
                  <div className="form-group">
                    <label htmlFor="prod-loc">Outlets / Locations</label>
                    <input id="prod-loc" name="locations" maxLength={200} value={form.locations || ''} onChange={change} placeholder="e.g. Marina Bay, Orchard" />
                  </div>
                </>
              )}
              <div className="form-group">
                <label htmlFor="business-description">{resource === 'posts' ? 'Post' : 'Description'}</label>
                <textarea
                  id="business-description"
                  name={resource === 'posts' ? 'body' : 'description'}
                  value={resource === 'posts' ? form.body : form.description}
                  onChange={change}
                  maxLength={5000}
                  required
                />
              </div>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                <button type="submit" className="submit-btn">{editing ? 'Save Changes' : 'Publish'}</button>
                {editing && (
                  <button
                    type="button"
                    className="btn-outline"
                    onClick={() => { setEditing(null); setForm(INITIAL[resource]); }}
                  >
                    Cancel Editing
                  </button>
                )}
              </div>
            </form>
          </section>

          <section className="card">
            <h2>Your {resource} ({items.length})</h2>
            {items.length === 0 && <p className="sub-text">Nothing published yet in this category.</p>}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {items.map((item) => {
                const summary =
                  resource === 'events'
                    ? `${item.dateTime} · ${item.venue}`
                    : resource === 'services'
                      ? item.schedule
                      : resource === 'posts'
                        ? item.body
                        : item.description;
                const badgeText =
                  resource === 'events'
                    ? item.status
                    : resource === 'services'
                      ? `SGD $${Number(item.price || 0).toFixed(2)}`
                      : resource === 'products'
                        ? (Number(item.price || 0) > 0 ? `SGD $${Number(item.price).toFixed(2)}` : 'Free Perk')
                        : item.type || 'Listing';
                return (
                  <div key={item.id} className="business-item-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <strong style={{ fontSize: '1rem', color: '#0f172a' }}>{item.title}</strong>
                      <span style={{ fontSize: '0.75rem', padding: '0.15rem 0.5rem', borderRadius: '999px', background: '#f1f5f9', color: '#334155', fontWeight: 600 }}>
                        {badgeText}
                      </span>
                    </div>
                    <span className="sub-text" style={{ fontSize: '0.84rem', display: 'block', marginTop: '0.25rem' }}>
                      {summary && summary.length > 130 ? `${summary.slice(0, 130)}...` : summary}
                    </span>
                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.6rem' }}>
                      <button type="button" className="btn-outline btn-sm" onClick={() => setViewingItem(item)}>View Details</button>
                      {resource === 'events' && (
                        <button type="button" className="btn-outline btn-sm" onClick={() => viewAttendees(item)}>Attendees</button>
                      )}
                      {(resource !== 'events' || item.status === 'scheduled') && (
                        <>
                          <button type="button" className="btn-outline btn-sm" onClick={() => startEditing(item)}>Edit</button>
                          <button
                            type="button"
                            className="btn-outline btn-sm"
                            style={{ color: '#dc2626', borderColor: '#fecaca' }}
                            onClick={() => remove(item)}
                          >
                            {resource === 'events' ? 'Cancel Event' : 'Remove'}
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      )}

      {resource === 'challenges' && (
        <BusinessInsights mode="challenges" onUpdateCounts={refreshOverview} />
      )}

      {resource === 'analytics' && (
        <BusinessInsights mode="analytics" onUpdateCounts={refreshOverview} />
      )}

      {viewingItem && (
        <div className="modal-overlay" onClick={() => setViewingItem(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h2>{viewingItem.title}</h2>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem', margin: '1rem 0' }}>
              {resource === 'services' && (
                <>
                  <p><strong>Category:</strong> {viewingItem.category?.replace(/_/g, ' ')}</p>
                  <p><strong>Price:</strong> SGD ${Number(viewingItem.price || 0).toFixed(2)}</p>
                  <p><strong>Schedule:</strong> {viewingItem.schedule}</p>
                  <p><strong>Description:</strong></p>
                  <p className="sub-text" style={{ whiteSpace: 'pre-wrap', lineHeight: 1.5 }}>{viewingItem.description}</p>
                </>
              )}
              {resource === 'events' && (
                <>
                  <p><strong>Status:</strong> {viewingItem.status}</p>
                  <p><strong>Date &amp; Time:</strong> {viewingItem.dateTime}</p>
                  <p><strong>Venue:</strong> {viewingItem.venue}</p>
                  <p><strong>Capacity:</strong> {viewingItem.capacity}</p>
                  <p><strong>Description:</strong></p>
                  <p className="sub-text" style={{ whiteSpace: 'pre-wrap', lineHeight: 1.5 }}>{viewingItem.description}</p>
                </>
              )}
              {resource === 'posts' && (
                <>
                  <p><strong>Type:</strong> {viewingItem.type}</p>
                  {viewingItem.expiresAt && <p><strong>Expires At:</strong> {viewingItem.expiresAt}</p>}
                  <p><strong>Content:</strong></p>
                  <p className="sub-text" style={{ whiteSpace: 'pre-wrap', lineHeight: 1.5 }}>{viewingItem.body}</p>
                </>
              )}
              {resource === 'products' && (
                <>
                  <p><strong>Offering Type:</strong> {viewingItem.type === 'partner_perk' ? 'Sponsored Perk / Voucher' : 'Partner Training Program'}</p>
                  <p><strong>Price:</strong> {Number(viewingItem.price || 0) > 0 ? `SGD $${Number(viewingItem.price).toFixed(2)}` : 'Free Sponsored Perk'}</p>
                  {viewingItem.content?.redeemCode && <p><strong>Voucher Code:</strong> <code>{viewingItem.content.redeemCode}</code></p>}
                  {viewingItem.content?.validUntil && <p><strong>Valid Until:</strong> {viewingItem.content.validUntil}</p>}
                  {viewingItem.content?.locations && <p><strong>Locations:</strong> {viewingItem.content.locations}</p>}
                  <p><strong>Description:</strong></p>
                  <p className="sub-text" style={{ whiteSpace: 'pre-wrap', lineHeight: 1.5 }}>{viewingItem.description}</p>
                </>
              )}
            </div>
            <button type="button" className="submit-btn" onClick={() => setViewingItem(null)}>Close</button>
          </div>
        </div>
      )}

      {attendeesData && (
        <div className="modal-overlay" onClick={() => setAttendeesData(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h2>Registrations: {attendeesData.event.title}</h2>
            <p className="sub-text">
              Capacity: {attendeesData.count} / {attendeesData.event.capacity} registered
            </p>
            <div style={{ margin: '1rem 0' }}>
              {attendeesData.registrations.length === 0 ? (
                <p>No participants registered yet.</p>
              ) : (
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th>Participant Name</th>
                      <th>Email</th>
                      <th>Registered Time</th>
                    </tr>
                  </thead>
                  <tbody>
                    {attendeesData.registrations.map((reg) => (
                      <tr key={reg.id}>
                        <td>{reg.user.name}</td>
                        <td>{reg.user.email}</td>
                        <td>{reg.registeredAt ? new Date(reg.registeredAt).toLocaleString() : 'Confirmed'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            <button type="button" className="submit-btn" onClick={() => setAttendeesData(null)}>Close</button>
          </div>
        </div>
      )}
    </main>
  );
}
