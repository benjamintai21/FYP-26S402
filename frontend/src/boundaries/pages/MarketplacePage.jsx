/* eslint-disable react-hooks/set-state-in-effect */
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { getMarketplace, reserveOffering, cancelOfferingReservation, getEventNotifications } from '../api';
import { MEMBER_ROLES } from '../../controls/roles';
import Community from '../components/Community';
import Icon from '../components/Icon';

export default function MarketplacePage() {
  const { user } = useApp();
  const member = user && MEMBER_ROLES.includes(user.role);

  const [data, setData] = useState({ services: [], events: [], posts: [] });
  const [notifications, setNotifications] = useState([]);
  const [activeCategory, setActiveCategory] = useState('all'); // 'all' | 'events' | 'services' | 'bookings' | 'posts' | 'challenges'
  const [serviceFilter, setServiceFilter] = useState('all');
  const [openSpotsOnly, setOpenSpotsOnly] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [busyId, setBusyId] = useState(null);
  const [bookingModal, setBookingModal] = useState(null); // { resource, item, mode: 'reserve' | 'ticket' | 'cancel' }
  const [bookingPrefs, setBookingPrefs] = useState({ slot: 'Morning (7am – 11am)', level: 'All Levels', note: '' });
  const [bookingRef, setBookingRef] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const loadData = async (active = true) => {
    try {
      const result = await getMarketplace();
      if (active) setData(result);
    } catch (err) {
      if (active) setError(err.message);
    } finally {
      if (active) setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    loadData(active);
    if (member) {
      getEventNotifications()
        .then((result) => { if (active) setNotifications(result.notifications || []); })
        .catch(() => {});
    }
    return () => { active = false; };
  }, [member]);

  const openBookingModal = (resource, item, mode = 'reserve') => {
    setError('');
    setBookingPrefs({ slot: 'Morning (7am – 11am)', level: 'All Levels', note: '' });
    setBookingRef('');
    setBookingModal({ resource, item, mode });
  };

  const downloadCalendarInvite = (item) => {
    const start = item.dateTime ? new Date(item.dateTime) : new Date();
    const end = new Date(start.getTime() + 60 * 60 * 1000);
    const fmt = (d) => d.toISOString().replace(/[-:]/g, '').split('.')[0] + 'Z';
    const ics = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      'PRODID:-//Healthy360//Marketplace//EN',
      'BEGIN:VEVENT',
      `SUMMARY:${item.title}`,
      `DTSTART:${fmt(start)}`,
      `DTEND:${fmt(end)}`,
      `LOCATION:${item.venue || item.schedule || 'Healthy360 Partner Studio'}`,
      `DESCRIPTION:${(item.description || '').replace(/\n/g, ' ')}`,
      'END:VEVENT',
      'END:VCALENDAR',
    ].join('\r\n');
    const blob = new Blob([ics], { type: 'text/calendar;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${(item.title || 'session').toLowerCase().replace(/[^a-z0-9]+/g, '-')}.ics`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleReserve = async (resource, id, title) => {
    setError('');
    setMessage('');
    setBusyId(`${resource}-${id}`);
    try {
      const res = await reserveOffering(resource, id);
      setMessage(res.message || `Successfully reserved spot for "${title}"!`);
      const refCode = `H360-${resource === 'events' ? 'EVT' : 'SVC'}-${String(id).padStart(3, '0')}`;
      setBookingRef(refCode);

      // Optimistic UI update
      setData((prev) => {
        const next = { ...prev };
        next[resource] = next[resource].map((item) => {
          if (item.id === id) {
            const registered_count = (item.registered_count || 0) + 1;
            const spots_left = item.capacity ? Math.max(0, item.capacity - registered_count) : item.spots_left;
            return {
              ...item,
              is_reserved: true,
              registered_count,
              spots_left,
              is_full: spots_left === 0,
            };
          }
          return item;
        });
        return next;
      });

      setBookingModal((prev) => (prev && prev.item.id === id ? { ...prev, mode: 'ticket' } : prev));

      // Background fresh fetch to guarantee state sync
      loadData(true);
    } catch (err) {
      setError(err.message || 'Could not complete reservation.');
    } finally {
      setBusyId(null);
    }
  };

  const handleCancel = async (resource, id, title) => {
    setError('');
    setMessage('');
    setBusyId(`${resource}-${id}`);
    try {
      const res = await cancelOfferingReservation(resource, id);
      setMessage(res.message || `Reservation for "${title}" cancelled.`);

      // Optimistic UI update
      setData((prev) => {
        const next = { ...prev };
        next[resource] = next[resource].map((item) => {
          if (item.id === id) {
            const registered_count = Math.max(0, (item.registered_count || 1) - 1);
            const spots_left = item.capacity ? item.capacity - registered_count : item.spots_left;
            return {
              ...item,
              is_reserved: false,
              registered_count,
              spots_left,
              is_full: false,
            };
          }
          return item;
        });
        return next;
      });

      setBookingModal(null);
      loadData(true);
    } catch (err) {
      setError(err.message || 'Could not cancel reservation.');
    } finally {
      setBusyId(null);
    }
  };

  const formatDateTime = (isoStr) => {
    if (!isoStr) return '';
    try {
      const d = new Date(isoStr);
      return d.toLocaleDateString('en-SG', {
        weekday: 'short',
        day: 'numeric',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return isoStr;
    }
  };

  // Filter items by search query
  const matchesSearch = (item) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      (item.title && item.title.toLowerCase().includes(q)) ||
      (item.business && item.business.toLowerCase().includes(q)) ||
      (item.description && item.description.toLowerCase().includes(q)) ||
      (item.venue && item.venue.toLowerCase().includes(q))
    );
  };

  const filteredEvents = data.events
    .filter((item) => !openSpotsOnly || !item.is_full)
    .filter(matchesSearch);
  const filteredServices = data.services
    .filter((item) => serviceFilter === 'all' || item.category === serviceFilter)
    .filter(matchesSearch);
  const filteredPosts = data.posts.filter(matchesSearch);

  // My Bookings (events + services where is_reserved is true)
  const myReservedEvents = data.events.filter((e) => e.is_reserved);
  const myReservedServices = data.services.filter((s) => s.is_reserved);
  const totalBookingsCount = myReservedEvents.length + myReservedServices.length;

  return (
    <main className="dashboard-container" style={{ display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>
      {/* HEADER */}
      <header className="page-header" style={{ marginBottom: 0 }}>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fff7ed', color: '#9a3412', padding: '0.25rem 0.75rem', borderRadius: '999px', fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.5rem' }}>
          <Icon name="compass" size={14} /> Community &amp; Partner Ecosystem
        </div>
        <h1 style={{ margin: 0, fontSize: '2.2rem' }}>Explore &amp; Discover</h1>
        <p className="sub-text" style={{ fontSize: '1rem', marginTop: '0.25rem' }}>
          Join community workouts, book local fitness coaching, browse partner tips, and join step challenges.
        </p>
      </header>

      {user?.role === 'business' && (
        <section
          className="card"
          style={{
            background: '#f0f4fa',
            border: '1px solid #c5d4ea',
            padding: '0.9rem 1.2rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '0.75rem',
            flexWrap: 'wrap',
          }}
        >
          <span style={{ color: '#0b1b34', fontSize: '0.9rem', fontWeight: 500 }}>
            <strong>Partner Preview Mode:</strong> Read-only view of how your offerings appear to Healthy360 members.
          </span>
          <Link to="/business" className="btn-outline btn-sm" style={{ textDecoration: 'none' }}>
            &larr; Back to Partner Portal
          </Link>
        </section>
      )}

      {/* EVENT NOTIFICATIONS ALERT */}
      {notifications.length > 0 && (
        <section className="card" style={{ background: '#fffbeb', border: '1.5px solid #f59e0b', padding: '1rem 1.25rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontWeight: 700, color: '#92400e', marginBottom: '0.4rem' }}>
            <Icon name="info" size={18} /> Schedule Updates on Your Registered Events
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
            {notifications.map((notice) => (
              <p key={notice.id} style={{ margin: 0, fontSize: '0.9rem', color: '#78350f' }}>
                • <strong>{notice.message}</strong> ({notice.event?.title} · {notice.event?.dateTime} · {notice.event?.venue})
              </p>
            ))}
          </div>
        </section>
      )}

      {/* STATUS & FEEDBACK NOTICES */}
      {message && (
        <div style={{ background: '#fff7ed', border: '1px solid #f97316', color: '#9a3412', padding: '0.75rem 1rem', borderRadius: '8px', fontWeight: 500 }}>
          {message}
        </div>
      )}
      {error && <div className="alert-error" role="alert">{error}</div>}

      {/* SEARCH AND CATEGORY FILTER TABS */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
        {/* Search input */}
        <div style={{ position: 'relative' }}>
          <input
            type="text"
            placeholder="Search events, gym classes, coaches, venues..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            style={{
              padding: '0.75rem 1rem 0.75rem 2.5rem',
              borderRadius: '10px',
              border: '1.5px solid #d1d5db',
              width: '100%',
              fontSize: '0.95rem',
            }}
          />
          <span style={{ position: 'absolute', left: '12px', top: '50%', transform: 'translateY(-50%)', color: '#9ca3af' }}>
            <Icon name="compass" size={18} />
          </span>
          {searchQuery && (
            <button
              type="button"
              style={{ position: 'absolute', right: '12px', top: '50%', transform: 'translateY(-50%)', background: 'transparent', border: 'none', cursor: 'pointer', color: '#6b7280' }}
              onClick={() => setSearchQuery('')}
            >
              ✕
            </button>
          )}
        </div>

        {/* Filter Pills */}
        <div className="scroll-tabs">
          {[
            { id: 'all', label: 'All Offerings', count: data.events.length + data.services.length + data.posts.length },
            { id: 'events', label: '📅 Events & Workshops', count: data.events.length },
            { id: 'services', label: '🏋️ Services & Training', count: data.services.length },
            { id: 'bookings', label: '🎟️ My Bookings', count: totalBookingsCount },
            { id: 'posts', label: '📢 Community Feed', count: data.posts.length },
            { id: 'challenges', label: '🏆 Step Challenges', count: null },
          ].map((tab) => {
            const isActive = activeCategory === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                style={{
                  padding: '0.55rem 1.15rem',
                  borderRadius: '999px',
                  border: `1.5px solid ${isActive ? '#f97316' : '#e5e7eb'}`,
                  background: isActive ? '#fff7ed' : '#ffffff',
                  color: isActive ? '#9a3412' : '#4b5563',
                  fontWeight: isActive ? 700 : 500,
                  fontSize: '0.88rem',
                  cursor: 'pointer',
                  whiteSpace: 'nowrap',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  boxShadow: isActive ? '0 1px 2px rgba(16,185,129,0.1)' : 'none',
                }}
                onClick={() => setActiveCategory(tab.id)}
              >
                <span>{tab.label}</span>
                {tab.count !== null && (
                  <span style={{ background: isActive ? '#f97316' : '#f3f4f6', color: isActive ? '#ffffff' : '#6b7280', fontSize: '0.72rem', padding: '0.1rem 0.45rem', borderRadius: '999px', fontWeight: 700 }}>
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {loading && <div style={{ textAlign: 'center', padding: '3rem', color: '#6b7280' }}>Loading marketplace offerings...</div>}

      {/* TAB: MY BOOKINGS ONLY */}
      {activeCategory === 'bookings' && (
        <section>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h2 style={{ fontSize: '1.4rem', margin: 0 }}>My Active Bookings & Reservations</h2>
            <span style={{ fontSize: '0.85rem', color: '#6b7280' }}>{totalBookingsCount} active reservation(s)</span>
          </div>

          {totalBookingsCount === 0 ? (
            <div className="card" style={{ textAlign: 'center', padding: '3rem 1.5rem' }}>
              <div style={{ width: '56px', height: '56px', borderRadius: '50%', background: '#f3f4f6', color: '#9ca3af', display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 1rem auto' }}>
                <Icon name="calendar" size={28} />
              </div>
              <h3 style={{ marginBottom: '0.5rem' }}>No Active Reservations</h3>
              <p className="sub-text" style={{ maxWidth: '420px', margin: '0 auto 1.5rem auto' }}>
                You have not reserved any events or fitness services yet. Browse upcoming workshops or classes to reserve your spot.
              </p>
              <button type="button" className="submit-btn" onClick={() => setActiveCategory('events')}>
                Browse Upcoming Events
              </button>
            </div>
          ) : (
            <div className="responsive-card-grid">
              {/* Reserved Events */}
              {myReservedEvents.map((evt) => (
                <div key={`booked-evt-${evt.id}`} className="card" style={{ border: '2px solid #f97316', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                      <span style={{ background: '#fff7ed', color: '#9a3412', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                        CONFIRMED EVENT
                      </span>
                      <span style={{ fontSize: '0.8rem', color: '#6b7280' }}>By {evt.business}</span>
                    </div>
                    <h3 style={{ fontSize: '1.2rem', margin: '0 0 0.5rem 0' }}>{evt.title}</h3>
                    <p className="sub-text" style={{ fontSize: '0.88rem', margin: '0 0 0.75rem 0' }}>{evt.description}</p>
                    <div style={{ fontSize: '0.85rem', color: '#374151', display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                      <div>📅 <strong>Date:</strong> {formatDateTime(evt.dateTime)}</div>
                      <div>📍 <strong>Venue:</strong> {evt.venue}</div>
                    </div>
                  </div>
                  <div style={{ marginTop: '1.25rem', borderTop: '1px solid #e5e7eb', paddingTop: '0.75rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ color: '#ea580c', fontSize: '0.85rem', fontWeight: 600 }}>✓ Spot Secured</span>
                    <button
                      type="button"
                      className="btn-outline btn-sm"
                      style={{ color: '#dc2626', borderColor: '#fca5a5' }}
                      onClick={() => openBookingModal('events', evt, 'cancel')}
                      disabled={busyId === `events-${evt.id}`}
                    >
                      {busyId === `events-${evt.id}` ? 'Cancelling...' : 'Manage / Cancel'}
                    </button>
                  </div>
                </div>
              ))}

              {/* Reserved Services */}
              {myReservedServices.map((svc) => (
                <div key={`booked-svc-${svc.id}`} className="card" style={{ border: '2px solid #f97316', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                      <span style={{ background: '#fff7ed', color: '#9a3412', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                        CONFIRMED SERVICE
                      </span>
                      <span style={{ fontSize: '0.8rem', color: '#6b7280' }}>By {svc.business}</span>
                    </div>
                    <h3 style={{ fontSize: '1.2rem', margin: '0 0 0.5rem 0' }}>{svc.title}</h3>
                    <p className="sub-text" style={{ fontSize: '0.88rem', margin: '0 0 0.75rem 0' }}>{svc.description}</p>
                    <div style={{ fontSize: '0.85rem', color: '#374151', display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                      <div>🕒 <strong>Schedule:</strong> {svc.schedule}</div>
                      <div>💰 <strong>Fee:</strong> {svc.price}</div>
                    </div>
                  </div>
                  <div style={{ marginTop: '1.25rem', borderTop: '1px solid #e5e7eb', paddingTop: '0.75rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ color: '#ea580c', fontSize: '0.85rem', fontWeight: 600 }}>✓ Service Reserved</span>
                    <button
                      type="button"
                      className="btn-outline btn-sm"
                      style={{ color: '#dc2626', borderColor: '#fca5a5' }}
                      onClick={() => openBookingModal('services', svc, 'cancel')}
                      disabled={busyId === `services-${svc.id}`}
                    >
                      {busyId === `services-${svc.id}` ? 'Cancelling...' : 'Manage / Cancel'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* SECTION: EVENTS & WORKSHOPS */}
      {(activeCategory === 'all' || activeCategory === 'events') && (
        <section>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap', gap: '0.5rem' }}>
            <h2 style={{ fontSize: '1.4rem', margin: 0 }}>Fitness Events & Workshops</h2>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.85rem', color: '#475569', cursor: 'pointer', fontWeight: 500 }}>
              <input
                type="checkbox"
                checked={openSpotsOnly}
                onChange={(e) => setOpenSpotsOnly(e.target.checked)}
                style={{ width: 'auto', margin: 0 }}
              />
              Open spots only ({filteredEvents.length})
            </label>
          </div>

          {filteredEvents.length === 0 ? (
            <p className="sub-text">No matching fitness events found.</p>
          ) : (
            <div className="responsive-card-grid">
              {filteredEvents.map((item) => (
                <div key={`evt-${item.id}`} className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', border: item.is_reserved ? '2px solid #f97316' : '1px solid #e5e7eb', position: 'relative' }}>
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                      <span style={{ background: '#f3f4f6', color: '#374151', fontSize: '0.75rem', fontWeight: 600, padding: '0.2rem 0.55rem', borderRadius: '6px' }}>
                        By {item.business}
                      </span>
                      {item.is_reserved ? (
                        <span style={{ background: '#fff7ed', color: '#9a3412', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                          ✓ RESERVED
                        </span>
                      ) : item.is_full ? (
                        <span style={{ background: '#fef2f2', color: '#991b1b', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                          FULL
                        </span>
                      ) : (
                        <span style={{ background: '#f0f4fa', color: '#0b1b34', fontSize: '0.75rem', fontWeight: 600, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                          {item.spots_left != null ? `${item.spots_left} spots left` : 'Open'}
                        </span>
                      )}
                    </div>

                    <h3 style={{ fontSize: '1.2rem', margin: '0 0 0.4rem 0' }}>{item.title}</h3>
                    <p className="sub-text" style={{ fontSize: '0.9rem', margin: '0 0 1rem 0', lineHeight: 1.5 }}>
                      {item.description}
                    </p>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', fontSize: '0.85rem', color: '#4b5563', background: '#f9fafb', padding: '0.75rem', borderRadius: '8px' }}>
                      <div>📅 <strong>Date:</strong> {formatDateTime(item.dateTime)}</div>
                      <div>📍 <strong>Venue:</strong> {item.venue}</div>
                      <div>👥 <strong>Capacity:</strong> {item.capacity} attendees ({item.registered_count || 0} booked)</div>
                    </div>
                  </div>

                  <div style={{ marginTop: '1.25rem', paddingTop: '0.75rem', borderTop: '1px solid #f3f4f6' }}>
                    {item.is_reserved ? (
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
                        <button
                          type="button"
                          className="btn-outline btn-sm"
                          style={{ color: '#ea580c', borderColor: '#f97316' }}
                          onClick={() => openBookingModal('events', item, 'ticket')}
                        >
                          🎟️ View Pass
                        </button>
                        <button
                          type="button"
                          className="btn-outline btn-sm"
                          style={{ color: '#dc2626', borderColor: '#fca5a5' }}
                          onClick={() => openBookingModal('events', item, 'cancel')}
                          disabled={busyId === `events-${item.id}`}
                        >
                          Cancel
                        </button>
                      </div>
                    ) : member ? (
                      <button
                        type="button"
                        className="submit-btn"
                        style={{ width: '100%', padding: '0.65rem' }}
                        onClick={() => openBookingModal('events', item, 'reserve')}
                        disabled={item.is_full || busyId === `events-${item.id}`}
                      >
                        {item.is_full ? 'Event Full' : 'View Details & Reserve →'}
                      </button>
                    ) : !user ? (
                      <Link to="/login" className="btn-outline" style={{ display: 'block', textAlign: 'center', width: '100%' }}>
                        Sign In to Reserve
                      </Link>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* SECTION: SERVICES & MEMBERSHIPS */}
      {(activeCategory === 'all' || activeCategory === 'services') && (
        <section>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap', gap: '0.5rem' }}>
            <h2 style={{ fontSize: '1.4rem', margin: 0 }}>Fitness Services & Studio Classes</h2>
            <span style={{ fontSize: '0.85rem', color: '#6b7280' }}>{filteredServices.length} offerings</span>
          </div>
          <div className="scroll-tabs" style={{ marginBottom: '1rem' }}>
            {[
              { id: 'all', label: 'All Services' },
              { id: 'personal_training', label: 'Personal Training' },
              { id: 'group_class', label: 'Group Class' },
              { id: 'gym_membership', label: 'Gym Membership' },
              { id: 'wellness_program', label: 'Wellness Program' },
            ].map((cat) => (
              <button
                key={cat.id}
                type="button"
                className="btn-outline btn-sm"
                style={{
                  borderRadius: '999px',
                  background: serviceFilter === cat.id ? '#f0f4fa' : '#ffffff',
                  borderColor: serviceFilter === cat.id ? '#f97316' : '#e5e7eb',
                  color: serviceFilter === cat.id ? '#0b1b34' : '#4b5563',
                }}
                onClick={() => setServiceFilter(cat.id)}
              >
                {cat.label}
              </button>
            ))}
          </div>

          {filteredServices.length === 0 ? (
            <p className="sub-text">No matching fitness services found.</p>
          ) : (
            <div className="responsive-card-grid">
              {filteredServices.map((item) => (
                <div key={`svc-${item.id}`} className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', border: item.is_reserved ? '2px solid #f97316' : '1px solid #e5e7eb' }}>
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                      <span style={{ background: '#f3f4f6', color: '#374151', fontSize: '0.75rem', fontWeight: 600, padding: '0.2rem 0.55rem', borderRadius: '6px' }}>
                        By {item.business}
                      </span>
                      {item.is_reserved && (
                        <span style={{ background: '#fff7ed', color: '#9a3412', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                          ✓ RESERVED
                        </span>
                      )}
                    </div>

                    <h3 style={{ fontSize: '1.2rem', margin: '0 0 0.4rem 0' }}>{item.title}</h3>
                    <p className="sub-text" style={{ fontSize: '0.9rem', margin: '0 0 1rem 0', lineHeight: 1.5 }}>
                      {item.description}
                    </p>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', fontSize: '0.85rem', color: '#4b5563', background: '#f9fafb', padding: '0.75rem', borderRadius: '8px' }}>
                      <div>🕒 <strong>Schedule:</strong> {item.schedule}</div>
                      <div>💰 <strong>Pricing:</strong> {item.price}</div>
                    </div>
                  </div>

                  <div style={{ marginTop: '1.25rem', paddingTop: '0.75rem', borderTop: '1px solid #f3f4f6' }}>
                    {item.is_reserved ? (
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
                        <button
                          type="button"
                          className="btn-outline btn-sm"
                          style={{ color: '#ea580c', borderColor: '#f97316' }}
                          onClick={() => openBookingModal('services', item, 'ticket')}
                        >
                          🎟️ View Pass
                        </button>
                        <button
                          type="button"
                          className="btn-outline btn-sm"
                          style={{ color: '#dc2626', borderColor: '#fca5a5' }}
                          onClick={() => openBookingModal('services', item, 'cancel')}
                          disabled={busyId === `services-${item.id}`}
                        >
                          Cancel
                        </button>
                      </div>
                    ) : member ? (
                      <button
                        type="button"
                        className="submit-btn"
                        style={{ width: '100%', padding: '0.65rem' }}
                        onClick={() => openBookingModal('services', item, 'reserve')}
                        disabled={busyId === `services-${item.id}`}
                      >
                        View Details & Reserve →
                      </button>
                    ) : !user ? (
                      <Link to="/login" className="btn-outline" style={{ display: 'block', textAlign: 'center', width: '100%' }}>
                        Sign In to Reserve
                      </Link>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* SECTION: COMMUNITY FEED & TIPS */}
      {(activeCategory === 'all' || activeCategory === 'posts') && (
        <section>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h2 style={{ fontSize: '1.4rem', margin: 0 }}>Community Updates & Partner Tips</h2>
            <span style={{ fontSize: '0.85rem', color: '#6b7280' }}>{filteredPosts.length} posts</span>
          </div>

          {filteredPosts.length === 0 ? (
            <p className="sub-text">No community posts published yet.</p>
          ) : (
            <div className="responsive-card-grid">
              {filteredPosts.map((post) => (
                <div key={`post-${post.id}`} className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                      <span style={{ background: '#f3f4f6', color: '#374151', fontSize: '0.75rem', fontWeight: 600, padding: '0.2rem 0.55rem', borderRadius: '6px' }}>
                        From {post.business}
                      </span>
                    </div>
                    <h3 style={{ fontSize: '1.15rem', margin: '0 0 0.5rem 0' }}>{post.title}</h3>
                    <p style={{ fontSize: '0.92rem', color: '#374151', lineHeight: 1.6, margin: 0 }}>
                      {post.body || post.description}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* SECTION: STEP CHALLENGES & COHORTS */}
      {(activeCategory === 'all' || activeCategory === 'challenges') && (
        <section>
          <div style={{ marginBottom: '1rem' }}>
            <h2 style={{ fontSize: '1.4rem', margin: 0 }}>
              {member ? 'Community Step Challenges & Cohorts' : 'Community Step Challenges'}
            </h2>
            <p className="sub-text" style={{ margin: '0.2rem 0 0 0' }}>
              {member
                ? 'Compete on public leaderboards under a privacy-safe pseudonym, or opt in to anonymous business research cohorts.'
                : 'Live community leaderboards powered by privacy-safe pseudonyms.'}
            </p>
          </div>
          <Community member={Boolean(member)} />
        </section>
      )}
      {/* INTERACTIVE BOOKING / PASS / CANCEL MODAL */}
      {bookingModal && (
        <div className="modal-overlay" onClick={() => setBookingModal(null)}>
          <div className="modal" style={{ maxWidth: '500px', width: '92%' }} onClick={(e) => e.stopPropagation()}>
            {bookingModal.mode === 'reserve' && (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem', marginBottom: '0.75rem' }}>
                  <div>
                    <span style={{ background: '#f0f4fa', color: '#0b1b34', fontSize: '0.72rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                      {bookingModal.resource === 'events' ? 'WORKSHOP / EVENT BOOKING' : 'FITNESS SERVICE BOOKING'}
                    </span>
                    <h2 style={{ margin: '0.4rem 0 0 0', fontSize: '1.3rem' }}>{bookingModal.item.title}</h2>
                    <p className="sub-text" style={{ margin: '0.15rem 0 0 0', fontSize: '0.85rem' }}>Hosted by {bookingModal.item.business}</p>
                  </div>
                  <button type="button" className="btn-outline btn-sm" onClick={() => setBookingModal(null)}>✕</button>
                </div>

                <p style={{ fontSize: '0.9rem', color: '#374151', lineHeight: 1.5, margin: '0 0 1rem 0' }}>
                  {bookingModal.item.description}
                </p>

                <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '10px', padding: '0.85rem', marginBottom: '1rem', fontSize: '0.86rem', display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                  {bookingModal.resource === 'events' ? (
                    <>
                      <div>📅 <strong>Date & Time:</strong> {formatDateTime(bookingModal.item.dateTime)}</div>
                      <div>📍 <strong>Venue:</strong> {bookingModal.item.venue}</div>
                      <div>
                        👥 <strong>Availability:</strong> {bookingModal.item.spots_left} of {bookingModal.item.capacity} spots left
                        <div style={{ width: '100%', height: '6px', background: '#e2e8f0', borderRadius: '999px', marginTop: '0.35rem', overflow: 'hidden' }}>
                          <div style={{
                            width: `${Math.min(100, Math.round(((bookingModal.item.registered_count || 0) / (bookingModal.item.capacity || 1)) * 100))}%`,
                            height: '100%',
                            background: '#f97316',
                          }} />
                        </div>
                      </div>
                    </>
                  ) : (
                    <>
                      <div>🏷️ <strong>Category:</strong> {bookingModal.item.category?.replace(/_/g, ' ')}</div>
                      <div>🕒 <strong>Schedule:</strong> {bookingModal.item.schedule}</div>
                      <div>💰 <strong>Fee:</strong> SGD ${Number(bookingModal.item.price || 0).toFixed(2)}</div>
                    </>
                  )}
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', marginBottom: '1.25rem' }}>
                  {bookingModal.resource === 'services' ? (
                    <div className="form-group" style={{ marginBottom: 0 }}>
                      <label htmlFor="booking-slot">Preferred Time Slot</label>
                      <select
                        id="booking-slot"
                        value={bookingPrefs.slot}
                        onChange={(e) => setBookingPrefs({ ...bookingPrefs, slot: e.target.value })}
                      >
                        <option value="Morning (7am – 11am)">Morning (7am – 11am)</option>
                        <option value="Afternoon (12pm – 5pm)">Afternoon (12pm – 5pm)</option>
                        <option value="Evening (6pm – 9pm)">Evening (6pm – 9pm)</option>
                      </select>
                    </div>
                  ) : (
                    <div className="form-group" style={{ marginBottom: 0 }}>
                      <label htmlFor="booking-level">Experience Level</label>
                      <select
                        id="booking-level"
                        value={bookingPrefs.level}
                        onChange={(e) => setBookingPrefs({ ...bookingPrefs, level: e.target.value })}
                      >
                        <option value="All Levels">All Levels Welcome</option>
                        <option value="Beginner">Beginner / First-Timer</option>
                        <option value="Intermediate">Intermediate</option>
                      </select>
                    </div>
                  )}
                  <div className="form-group" style={{ marginBottom: 0 }}>
                    <label htmlFor="booking-note">Note for Instructor (optional)</label>
                    <input
                      id="booking-note"
                      type="text"
                      placeholder="e.g., First session, knee recovery focus..."
                      value={bookingPrefs.note}
                      onChange={(e) => setBookingPrefs({ ...bookingPrefs, note: e.target.value })}
                    />
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '0.75rem' }}>
                  <button type="button" className="btn-outline" style={{ flex: 1 }} onClick={() => setBookingModal(null)}>
                    Close
                  </button>
                  <button
                    type="button"
                    className="submit-btn"
                    style={{ flex: 2 }}
                    disabled={busyId === `${bookingModal.resource}-${bookingModal.item.id}`}
                    onClick={() => handleReserve(bookingModal.resource, bookingModal.item.id, bookingModal.item.title)}
                  >
                    {busyId === `${bookingModal.resource}-${bookingModal.item.id}` ? 'Confirming...' : 'Confirm Reservation ✓'}
                  </button>
                </div>
              </>
            )}

            {bookingModal.mode === 'ticket' && (
              <>
                <div style={{ textAlign: 'center', marginBottom: '1rem' }}>
                  <div style={{ width: '52px', height: '52px', borderRadius: '50%', background: '#fff7ed', color: '#ea580c', display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 0.6rem auto', fontSize: '1.5rem', fontWeight: 700 }}>
                    ✓
                  </div>
                  <span style={{ background: '#fff7ed', color: '#9a3412', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.7rem', borderRadius: '999px' }}>
                    CONFIRMED BOOKING PASS
                  </span>
                  <h2 style={{ margin: '0.5rem 0 0.2rem 0', fontSize: '1.3rem' }}>{bookingModal.item.title}</h2>
                  <p className="sub-text" style={{ margin: 0, fontSize: '0.85rem' }}>
                    Ref: <strong>{bookingRef || `H360-${bookingModal.resource === 'events' ? 'EVT' : 'SVC'}-${String(bookingModal.item.id).padStart(3, '0')}`}</strong>
                  </p>
                </div>

                <div style={{ background: '#f8fafc', border: '1.5px dashed #f97316', borderRadius: '12px', padding: '1rem', marginBottom: '1.25rem', fontSize: '0.88rem', display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                  <div>🏢 <strong>Host:</strong> {bookingModal.item.business}</div>
                  {bookingModal.resource === 'events' ? (
                    <>
                      <div>📅 <strong>When:</strong> {formatDateTime(bookingModal.item.dateTime)}</div>
                      <div>📍 <strong>Where:</strong> {bookingModal.item.venue}</div>
                      <div>🎯 <strong>Level:</strong> {bookingPrefs.level}</div>
                    </>
                  ) : (
                    <>
                      <div>🕒 <strong>Schedule:</strong> {bookingModal.item.schedule}</div>
                      <div>⏰ <strong>Preferred Slot:</strong> {bookingPrefs.slot}</div>
                    </>
                  )}
                  {bookingPrefs.note && <div>📝 <strong>Note:</strong> {bookingPrefs.note}</div>}
                </div>

                <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="btn-outline"
                    style={{ flex: 1 }}
                    onClick={() => downloadCalendarInvite(bookingModal.item)}
                  >
                    📅 Add to Calendar (.ics)
                  </button>
                  <button type="button" className="submit-btn" style={{ flex: 1 }} onClick={() => setBookingModal(null)}>
                    Done
                  </button>
                </div>
              </>
            )}

            {bookingModal.mode === 'cancel' && (
              <>
                <h2 style={{ margin: '0 0 0.5rem 0', fontSize: '1.25rem' }}>Cancel Reservation?</h2>
                <p className="sub-text" style={{ margin: '0 0 1rem 0', fontSize: '0.92rem' }}>
                  Are you sure you want to cancel your booking for <strong>{bookingModal.item.title}</strong>? Your spot will be released to other members immediately.
                </p>
                <div style={{ display: 'flex', gap: '0.75rem' }}>
                  <button type="button" className="btn-outline" style={{ flex: 1 }} onClick={() => setBookingModal(null)}>
                    Keep Booking
                  </button>
                  <button
                    type="button"
                    className="submit-btn"
                    style={{ flex: 1, background: '#dc2626' }}
                    disabled={busyId === `${bookingModal.resource}-${bookingModal.item.id}`}
                    onClick={() => handleCancel(bookingModal.resource, bookingModal.item.id, bookingModal.item.title)}
                  >
                    {busyId === `${bookingModal.resource}-${bookingModal.item.id}` ? 'Cancelling...' : 'Yes, Release Spot'}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
