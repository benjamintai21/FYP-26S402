import { useEffect, useState } from 'react';
import { useApp } from '../../controls/context/AppContext';
import { deleteBusinessItem, getBusinessItems, saveBusinessItem, getBusinessEventRegistrations, getBusinessProducts, createBusinessProduct, deleteBusinessProduct } from '../api';
import BusinessInsights from '../components/BusinessInsights';

const INITIAL = {
  services: { title: '', category: 'personal_training', description: '', price: '', schedule: '' },
  events: { title: '', description: '', dateTime: '', venue: '', capacity: 30 },
  posts: { title: '', type: 'announcement', body: '', expiresAt: '' },
  products: { title: '', type: 'partner_perk', description: '', price: '0', redeemCode: '', validUntil: '2026-12-31', locations: '' },
};

export default function BusinessPage() {
  const { user } = useApp();
  const [resource, setResource] = useState('services');
  const [form, setForm] = useState(INITIAL.services);
  const [editing, setEditing] = useState(null);
  const [items, setItems] = useState([]);
  const [viewingItem, setViewingItem] = useState(null);
  const [attendeesData, setAttendeesData] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  useEffect(() => {
    let active = true;
    const loader = resource === 'products' ? getBusinessProducts() : getBusinessItems(resource);
    loader.then((data) => { if (active) setItems(data.items || []); })
      .catch((err) => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [resource]);

  const selectResource = (value) => {
    setResource(value);
    setForm(INITIAL[value]);
    setEditing(null);
    setItems([]);
    setError('');
    setMessage('');
  };
  const change = (event) => setForm({ ...form, [event.target.name]: event.target.value });
  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    try {
      const body = { ...form };
      if (resource === 'services' || resource === 'products') body.price = Number(body.price || 0);
      if (resource === 'events') body.capacity = Number(body.capacity);
      if (resource === 'products') {
        await createBusinessProduct(body);
        setItems((await getBusinessProducts()).items || []);
      } else {
        await saveBusinessItem(resource, body, editing);
        setItems((await getBusinessItems(resource)).items);
      }
      setForm(INITIAL[resource]);
      setEditing(null);
      setMessage('Saved successfully.');
    } catch (err) { setError(err.message); }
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
    } catch (err) { setError(err.message); }
  };
  const viewAttendees = async (eventItem) => {
    setError('');
    try {
      const data = await getBusinessEventRegistrations(eventItem.id);
      setAttendeesData(data);
    } catch (err) { setError(err.message); }
  };
  return (
    <main className="dashboard-container">
      <header className="page-header"><h1>Business portal</h1><p>Welcome, {user.name}. Manage your published offerings.</p></header>
      <div className="form-group"><label htmlFor="business-resource">Manage</label><select id="business-resource" value={resource} onChange={(e) => selectResource(e.target.value)}>
        <option value="services">Services</option><option value="events">Events</option><option value="posts">Posts</option><option value="products">Store Perks & Programs</option>
      </select></div>
      {error && <div className="alert-error" role="alert">{error}</div>}
      {message && <p role="status">{message}</p>}
      <div className="content-grid">
        <section className="card">
          <h2>{editing ? 'Edit' : 'Create'} {resource.slice(0, -1)}</h2>
          <form onSubmit={submit}>
            <div className="form-group"><label htmlFor="business-title">Title</label><input id="business-title" name="title" value={form.title} onChange={change} maxLength={resource === 'posts' ? 180 : 150} required /></div>
            {resource === 'services' && <>
              <div className="form-group"><label htmlFor="business-category">Category</label><select id="business-category" name="category" value={form.category} onChange={change}><option value="personal_training">Personal training</option><option value="group_class">Group class</option><option value="gym_membership">Gym membership</option><option value="wellness_program">Wellness program</option></select></div>
              <div className="form-group"><label htmlFor="business-price">Price</label><input id="business-price" type="number" min="0" max="999999.99" step="0.01" name="price" value={form.price} onChange={change} required /></div>
              <div className="form-group"><label htmlFor="business-schedule">Schedule</label><input id="business-schedule" name="schedule" maxLength={255} value={form.schedule} onChange={change} required /></div>
            </>}
            {resource === 'events' && <>
              <div className="form-group"><label htmlFor="event-date">Date and time (local)</label><input id="event-date" name="dateTime" type="datetime-local" value={form.dateTime} onChange={change} required /></div>
              <div className="form-group"><label htmlFor="event-venue">Venue</label><input id="event-venue" name="venue" maxLength={255} value={form.venue} onChange={change} required /></div>
              <div className="form-group"><label htmlFor="event-capacity">Capacity</label><input id="event-capacity" type="number" min="1" max="100000" name="capacity" value={form.capacity} onChange={change} required /></div>
            </>}
            {resource === 'posts' && <>
              <div className="form-group"><label htmlFor="post-type">Post type</label><select id="post-type" name="type" value={form.type} onChange={change}><option value="announcement">Announcement</option><option value="tip">Tip</option><option value="promotion">Promotion</option></select></div>
              <div className="form-group"><label htmlFor="post-expiry">Expiry (optional, local)</label><input id="post-expiry" name="expiresAt" type="datetime-local" value={form.expiresAt || ''} onChange={change} /></div>
            </>}
            {resource === 'products' && <>
              <div className="form-group"><label htmlFor="prod-type">Store Offering Type</label><select id="prod-type" name="type" value={form.type} onChange={change}><option value="partner_perk">Sponsored Perk / Voucher</option><option value="partner_program">Partner Training Program</option></select></div>
              <div className="form-group"><label htmlFor="prod-price">Price (SGD, 0 for free perk)</label><input id="prod-price" type="number" min="0" max="9999" step="0.01" name="price" value={form.price} onChange={change} required /></div>
              <div className="form-group"><label htmlFor="prod-code">Voucher / Redeem Code (optional)</label><input id="prod-code" name="redeemCode" maxLength={40} value={form.redeemCode || ''} onChange={change} placeholder="e.g. H360-APEX20" /></div>
              <div className="form-group"><label htmlFor="prod-loc">Outlets / Locations</label><input id="prod-loc" name="locations" maxLength={200} value={form.locations || ''} onChange={change} placeholder="e.g. Marina Bay, Orchard" /></div>
            </>}
            <div className="form-group"><label htmlFor="business-description">{resource === 'posts' ? 'Post' : 'Description'}</label><textarea id="business-description" name={resource === 'posts' ? 'body' : 'description'} value={resource === 'posts' ? form.body : form.description} onChange={change} maxLength={5000} required /></div>
            <button type="submit" className="submit-btn">{editing ? 'Save changes' : 'Publish'}</button>
            {editing && <button type="button" className="btn-outline" onClick={() => { setEditing(null); setForm(INITIAL[resource]); }}>Cancel editing</button>}
          </form>
        </section>
        <section className="card">
          <h2>Your {resource}</h2>
          {items.length === 0 && <p className="sub-text">Nothing published yet.</p>}
          {items.map((item) => <div key={item.id} className="form-group">
            <strong>{item.title}</strong>
            <span>{resource === 'events' ? `${item.dateTime} · ${item.venue} · ${item.status}` : resource === 'services' ? `${item.schedule} · ${item.price}` : item.type}</span>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.4rem' }}>
              <button type="button" className="btn-outline" onClick={() => setViewingItem(item)}>View Details</button>
              {resource === 'events' && (
                <button type="button" className="btn-outline" onClick={() => viewAttendees(item)}>Attendees</button>
              )}
              {(resource !== 'events' || item.status === 'scheduled') && <>
                {resource !== 'products' && <button type="button" className="btn-outline" onClick={() => { setForm(item); setEditing(item.id); }}>Edit</button>}
                <button type="button" className="btn-outline" onClick={() => remove(item)}>{resource === 'events' ? 'Cancel event' : 'Remove'}</button>
              </>}
            </div>
          </div>)}
        </section>
      </div>
      <BusinessInsights />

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
                  <p><strong>Date & Time:</strong> {viewingItem.dateTime}</p>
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
