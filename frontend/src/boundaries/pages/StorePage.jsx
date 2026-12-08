import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { getProducts, purchaseProduct, redeemProductWithPoints, getPoints, getPurchases } from '../api';
import Icon from '../components/Icon';

export default function StorePage() {
  const { user, refreshUser } = useApp();
  const [products, setProducts] = useState([]);
  const [purchases, setPurchases] = useState([]);
  const [pointsBalance, setPointsBalance] = useState(user?.points_balance || 0);
  const [pointTxs, setPointTxs] = useState([]);
  const [showPointsHistory, setShowPointsHistory] = useState(false);
  const [usePointsDiscount, setUsePointsDiscount] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busyIds, setBusyIds] = useState(new Set());

  // Filter & UI states
  const [activeCategory, setActiveCategory] = useState('all'); // 'all' | 'meal_plan' | 'workout_plan' | 'article' | 'partner_perk' | 'partner_program'
  const [previewProduct, setPreviewProduct] = useState(null);
  const [activeReadingProduct, setActiveReadingProduct] = useState(null);
  const [showPurchaseSuccess, setShowPurchaseSuccess] = useState(null);

  useEffect(() => {
    let active = true;
    Promise.all([getProducts(), getPurchases(), getPoints().catch(() => null)])
      .then(([productData, purchaseData, pointsData]) => {
        if (!active) return;
        setProducts(productData.products || []);
        setPurchases(purchaseData.purchases || []);
        if (pointsData) {
          setPointsBalance(pointsData.pointsBalance ?? 0);
          setPointTxs(pointsData.transactions || []);
        }
      })
      .catch((err) => { if (active) setError(err.message); });
    return () => { active = false; };
  }, []);

  const isPurchased = (productId) => purchases.some(p => p.product_id === productId);
  const isPremiumUser = user?.role === 'premium';

  const handlePurchase = async (product) => {
    setError('');
    setMessage('');
    setBusyIds(prev => new Set(prev).add(product.id));
    try {
      const result = await purchaseProduct(product.id, { usePointsDiscount });
      const discountTxt = result.discountCents > 0 ? ` (saved SGD $${(result.discountCents / 100).toFixed(2)} with ${result.pointsSpent} pts!)` : '';
      setMessage((result.message || `Successfully unlocked ${product.title}!`) + discountTxt);
      setPurchases(prev => [...prev, result.purchase || { product_id: product.id, purchased_at: new Date().toISOString(), product }]);
      if (result.pointsBalance != null) setPointsBalance(result.pointsBalance);
      getPoints().then((pt) => setPointTxs(pt.transactions || [])).catch(() => {});
      if (refreshUser) refreshUser();
      setPreviewProduct(null);
      setUsePointsDiscount(false);
      setShowPurchaseSuccess(product);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyIds(prev => {
        const next = new Set(prev);
        next.delete(product.id);
        return next;
      });
    }
  };

  const handleRedeemPoints = async (product) => {
    setError('');
    setMessage('');
    setBusyIds(prev => new Set(prev).add(product.id));
    try {
      const result = await redeemProductWithPoints(product.id);
      setMessage(result.message || `Redeemed ${product.title} with points!`);
      setPurchases(prev => [...prev, result.purchase || { product_id: product.id, purchased_at: new Date().toISOString(), product }]);
      if (result.pointsBalance != null) setPointsBalance(result.pointsBalance);
      getPoints().then((pt) => setPointTxs(pt.transactions || [])).catch(() => {});
      if (refreshUser) refreshUser();
      setPreviewProduct(null);
      setShowPurchaseSuccess(product);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyIds(prev => {
        const next = new Set(prev);
        next.delete(product.id);
        return next;
      });
    }
  };

  const filteredProducts = products.filter(p => {
    if (!p.is_active) return false;
    // Rewards hub focuses strictly on Sponsor Perks & Vouchers (no meal/workout plans)
    return p.type === 'partner_perk';
  });

  const redeemedRewards = purchases.filter((p) => p.product?.type === 'partner_perk');

  const getCategoryLabel = (type) => {
    switch (type) {
      case 'meal_plan': return 'Meal Plan';
      case 'workout_plan': return 'Workout Program';
      case 'article': return 'Expert Article';
      case 'partner_perk': return 'Sponsor Perk';
      case 'partner_program': return 'Partner Program';
      default: return 'Wellness Resource';
    }
  };

  const getCategoryIcon = (type) => {
    switch (type) {
      case 'meal_plan': return 'target';
      case 'workout_plan': return 'activity';
      case 'article': return 'book';
      case 'partner_perk': return 'sparkles';
      case 'partner_program': return 'award';
      default: return 'compass';
    }
  };

  return (
    <main className="dashboard-container">
      {/* Header */}
      <header className="page-header" style={{ maxWidth: '840px', margin: '0 auto 2rem auto', textAlign: 'center' }}>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem', background: '#fff7ed', color: '#9a3412', padding: '0.35rem 0.85rem', borderRadius: '999px', fontSize: '0.85rem', fontWeight: 600, marginBottom: '0.75rem' }}>
          <Icon name="trophy" size={16} /> Healthy360 Rewards
        </div>
        <h1 style={{ fontSize: '2.25rem', marginBottom: '0.5rem' }}>Sponsor Perks & Partner Vouchers</h1>
        <p className="sub-text" style={{ fontSize: '1.05rem', margin: 0 }}>
          Earn Healthy360 Points through daily check-ins, workouts, goals, and challenges — redeem them here with zero cash required.
        </p>
      </header>

      {error && <div className="alert-error" role="alert" style={{ maxWidth: '1000px', margin: '0 auto 1.5rem auto' }}>{error}</div>}
      {message && <div style={{ maxWidth: '1000px', margin: '0 auto 1.5rem auto', padding: '0.75rem 1rem', background: '#fff7ed', color: '#9a3412', borderRadius: '8px', border: '1px solid #fed7aa' }}>{message}</div>}

      {/* Healthy360 Points Balance & Rewards Bar */}
      <section className="card" style={{ maxWidth: '1000px', margin: '0 auto 1.75rem auto', background: '#ffffff', border: '1.5px solid #f97316', padding: '1.15rem 1.35rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
          <div>
            <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#ea580c', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
              Healthy360 Rewards Wallet
            </div>
            <div style={{ fontSize: '1.65rem', fontWeight: 800, color: '#0f172a', margin: '0.15rem 0' }}>
              🏆 {pointsBalance.toLocaleString()} Points
            </div>
            <p className="sub-text" style={{ margin: 0, fontSize: '0.84rem' }}>
              Redeem Sponsor Perks & Expert Articles with points (no money required), or use points for SGD discounts on programs!
            </p>
          </div>
          <button
            type="button"
            className="btn-outline btn-sm"
            onClick={() => setShowPointsHistory(!showPointsHistory)}
          >
            {showPointsHistory ? 'Hide Points History' : `Points History (${pointTxs.length})`}
          </button>
        </div>

        {/* Informative How to Earn Points Grid */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '0.65rem', marginTop: '1rem' }}>
          {[
            { action: 'Daily Check-In', pts: '+15 pts / day', link: '/checkin', cta: 'Log Check-In →' },
            { action: 'Log a Workout', pts: '+25 pts / session', link: '/log', cta: 'Record Workout →' },
            { action: 'Complete a Goal', pts: '+100 pts / goal', link: '/profile?tab=goals', cta: 'View Goals →' },
            { action: 'Join & Finish Challenges', pts: '+50 join · +150 finish', link: '/marketplace', cta: 'Browse Challenges →' },
          ].map((way) => (
            <Link
              key={way.action}
              to={way.link}
              style={{
                background: '#ffffff',
                border: '1px solid #d1fae5',
                borderRadius: '10px',
                padding: '0.65rem 0.8rem',
                textDecoration: 'none',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                gap: '0.2rem',
              }}
            >
              <div style={{ fontSize: '0.82rem', fontWeight: 700, color: '#0f172a' }}>{way.action}</div>
              <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#ea580c' }}>{way.pts}</div>
              <div style={{ fontSize: '0.75rem', fontWeight: 600, color: '#0b1b34' }}>{way.cta}</div>
            </Link>
          ))}
        </div>

        {showPointsHistory && (
          <div style={{ marginTop: '1rem', paddingTop: '0.85rem', borderTop: '1px solid #d1fae5' }}>
            {pointTxs.length === 0 ? (
              <p className="sub-text" style={{ margin: 0, fontSize: '0.85rem' }}>No points activity yet. Join a step challenge or complete a goal to start earning!</p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', maxHeight: '200px', overflowY: 'auto' }}>
                {pointTxs.map((tx) => (
                  <div key={tx.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.84rem', background: '#ffffff', padding: '0.45rem 0.75rem', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                    <span style={{ color: '#334155' }}>{tx.description}</span>
                    <strong style={{ color: tx.amount >= 0 ? '#ea580c' : '#dc2626' }}>
                      {tx.amount >= 0 ? `+${tx.amount}` : tx.amount} pts
                    </strong>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Cross-link to Plus Studio Programs */}
      <div style={{ maxWidth: '1000px', margin: '0 auto 1.5rem auto', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
        <h2 style={{ fontSize: '1.35rem', margin: 0 }}>Available Sponsor Rewards ({filteredProducts.length})</h2>
        <Link to="/premium" className="btn-outline btn-sm" style={{ textDecoration: 'none' }}>
          Looking for Meal & Workout Programs? Open Plus Studio →
        </Link>
      </div>

      {/* Catalog Grid */}
      <section style={{ maxWidth: '1000px', margin: '0 auto 3rem auto' }}>
        {filteredProducts.length === 0 ? (
          <div className="card" style={{ textAlign: 'center', padding: '3rem 1rem' }}>
            <p className="sub-text">No items found in this category.</p>
          </div>
        ) : (
          <div className="responsive-card-grid">
            {filteredProducts.map((product) => {
              const owned = isPurchased(product.id);
              const isPointsOnly = product.type === 'partner_perk' || product.type === 'article' || product.price_cents === 0;
              const priceFormatted = isPointsOnly ? `${product.points_cost || 50} pts` : `SGD $${(product.price_cents / 100).toFixed(2)}`;
              const lockedForNonPremium = product.premium_only && !isPremiumUser;

              return (
                <div
                  key={product.id}
                  className="card"
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    border: owned ? '1.5px solid #f97316' : '1px solid #e5e7eb',
                    background: owned ? '#ffffff' : '#ffffff',
                    transition: 'transform 0.15s ease, box-shadow 0.15s ease',
                  }}
                >
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', gap: '0.4rem', flexWrap: 'wrap' }}>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.75rem', fontWeight: 700, textTransform: 'uppercase', color: product.is_sponsored ? '#7c3aed' : '#ea580c', background: product.is_sponsored ? '#f5f3ff' : '#fff7ed', padding: '0.2rem 0.5rem', borderRadius: '4px' }}>
                        <Icon name={getCategoryIcon(product.type)} size={14} /> {getCategoryLabel(product.type)}
                      </span>
                      {product.sponsor_name && (
                        <span style={{ fontSize: '0.74rem', fontWeight: 600, color: '#475569', background: '#f1f5f9', padding: '0.2rem 0.5rem', borderRadius: '4px' }}>
                          {product.is_sponsored ? `Sponsored by ${product.sponsor_name}` : `Partner: ${product.sponsor_name}`}
                        </span>
                      )}
                      {product.premium_only && (
                        <span style={{ fontSize: '0.75rem', fontWeight: 600, color: '#b45309', background: '#fef3c7', padding: '0.2rem 0.5rem', borderRadius: '4px' }}>
                          Plus Member
                        </span>
                      )}
                    </div>

                    <h3 style={{ fontSize: '1.25rem', margin: '0 0 0.5rem 0' }}>{product.title}</h3>
                    <p className="sub-text" style={{ fontSize: '0.9rem', marginBottom: '1rem', lineHeight: '1.5' }}>
                      {product.description}
                    </p>

                    {/* Meta info pills */}
                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1.25rem', fontSize: '0.8rem', color: '#6b7280' }}>
                      {product.content?.duration_days && <span>📅 {product.content.duration_days} Days</span>}
                      {product.content?.duration_weeks && <span>📅 {product.content.duration_weeks} Weeks</span>}
                      {product.content?.reading_time_minutes && <span>⏱️ {product.content.reading_time_minutes} min read</span>}
                      {product.content?.diet && <span style={{ textTransform: 'capitalize' }}>🌱 {product.content.diet}</span>}
                    </div>
                  </div>

                  <div style={{ borderTop: '1px solid #f3f4f6', paddingTop: '1rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div>
                      <span style={{ fontSize: '1.3rem', fontWeight: 'bold', color: isPointsOnly ? '#ea580c' : '#111827', display: 'block' }}>
                        {isPointsOnly ? `🏆 ${priceFormatted}` : priceFormatted}
                      </span>
                      {!isPointsOnly && (
                        <span style={{ fontSize: '0.78rem', fontWeight: 600, color: '#ea580c' }}>
                          or {product.points_cost || 50} pts
                        </span>
                      )}
                    </div>
                    <div>
                      {owned ? (
                        <button
                          type="button"
                          className="btn-outline"
                          style={{ borderColor: '#f97316', color: '#ea580c', fontWeight: 600 }}
                          onClick={() => setActiveReadingProduct(product)}
                        >
                          View Content
                        </button>
                      ) : lockedForNonPremium ? (
                        <Link to="/subscription" className="btn-outline" style={{ textDecoration: 'none', color: '#b45309', borderColor: '#fde68a' }}>
                          Unlock with Plus
                        </Link>
                      ) : (
                        <button
                          type="button"
                          className="submit-btn"
                          style={{ padding: '0.5rem 1rem' }}
                          onClick={() => setPreviewProduct(product)}
                        >
                          {isPointsOnly ? 'Redeem with Points' : 'Unlock / Redeem'}
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* REDEEMED VOUCHERS SECTION */}
      {redeemedRewards.length > 0 && (
        <section className="card" style={{ maxWidth: '1000px', margin: '0 auto 3rem auto' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h2 style={{ margin: 0 }}>My Redeemed Vouchers ({redeemedRewards.length})</h2>
            <span className="sub-text">Instant access anytime</span>
          </div>

          <div className="responsive-card-grid">
            {redeemedRewards.map((purchase) => {
              const product = products.find(p => p.id === purchase.product_id) || purchase.product;
              if (!product) return null;
              return (
                <div
                  key={purchase.id || purchase.product_id}
                  style={{
                    padding: '1rem',
                    background: '#f9fafb',
                    borderRadius: '8px',
                    border: '1px solid #e5e7eb',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                  }}
                >
                  <div>
                    <span style={{ fontSize: '0.75rem', fontWeight: 600, color: '#ea580c', textTransform: 'uppercase' }}>
                      {product.sponsor_name || 'Partner Voucher'}
                    </span>
                    <h4 style={{ margin: '0.25rem 0 0.5rem 0', fontSize: '1.05rem' }}>{product.title}</h4>
                    <p className="sub-text" style={{ fontSize: '0.85rem', margin: 0 }}>
                      Redeemed on {new Date(purchase.purchased_at).toLocaleDateString()}
                    </p>
                  </div>
                  <div style={{ marginTop: '1rem' }}>
                    <button
                      type="button"
                      className="submit-btn"
                      style={{ width: '100%', padding: '0.45rem', fontSize: '0.9rem' }}
                      onClick={() => setActiveReadingProduct(product)}
                    >
                      Open Voucher Pass
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* PRODUCT PREVIEW & CHECKOUT DRAWER */}
      {previewProduct && (
        <div className="modal-overlay" onClick={() => setPreviewProduct(null)}>
          <div className="modal" style={{ maxWidth: '500px' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
              <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#ea580c', textTransform: 'uppercase' }}>
                {getCategoryLabel(previewProduct.type)}
              </span>
              <button type="button" className="btn-outline" style={{ padding: '0.2rem 0.5rem' }} onClick={() => setPreviewProduct(null)}>✕</button>
            </div>

            <h2 style={{ fontSize: '1.5rem', margin: '0 0 0.5rem 0' }}>{previewProduct.title}</h2>
            <p className="sub-text" style={{ lineHeight: '1.5', marginBottom: '1.25rem' }}>{previewProduct.description}</p>

            {/* Included highlights */}
            <div style={{ background: '#f9fafb', borderRadius: '8px', padding: '1rem', border: '1px solid #e5e7eb', marginBottom: '1.5rem' }}>
              <h4 style={{ margin: '0 0 0.5rem 0', fontSize: '0.9rem', color: '#374151' }}>What’s Included:</h4>
              <ul style={{ margin: 0, paddingLeft: '1.25rem', fontSize: '0.9rem', color: '#4b5563', lineHeight: '1.6' }}>
                {previewProduct.type === 'meal_plan' && (
                  <>
                    <li>7-day structured plant-based meal schedule (Breakfast, Lunch, Dinner)</li>
                    <li>Simple ingredients list & balanced macros</li>
                    <li>Allergen & customization guidance</li>
                  </>
                )}
                {previewProduct.type === 'workout_plan' && (
                  <>
                    <li>4-week progressive training breakdown (3 sessions/week)</li>
                    <li>Pacing benchmarks calibrated to your recovery rate</li>
                    <li>Mobility & breathing cues for safe progression</li>
                  </>
                )}
                {previewProduct.type === 'partner_perk' && (
                  <>
                    <li>Official partner voucher code from {previewProduct.sponsor_name || 'Healthy360 Partner'}</li>
                    <li>Valid at {previewProduct.content?.locations || 'participating partner outlets'}</li>
                    <li>Instant redemption pass in your Rewards wallet</li>
                  </>
                )}
                {previewProduct.type === 'article' && (
                  <>
                    <li>Full expert-reviewed wellness guide</li>
                    <li>Circadian, physiological, and metabolic breakdowns</li>
                    <li>Actionable daily habit changes</li>
                  </>
                )}
              </ul>
            </div>

            {(() => {
              const isPointsOnlyModal = previewProduct.type === 'partner_perk' || previewProduct.type === 'article' || previewProduct.price_cents === 0;
              const ptsNeeded = previewProduct.points_cost || 50;
              return (
                <>
                  <div style={{ borderTop: '1px solid #e5e7eb', paddingTop: '1rem', marginBottom: '1rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div>
                      <span style={{ fontSize: '0.85rem', color: '#6b7280', display: 'block' }}>
                        {isPointsOnlyModal ? 'Points Reward (No money required)' : 'Price / Points'}
                      </span>
                      <span style={{ fontSize: '1.5rem', fontWeight: 'bold', color: isPointsOnlyModal ? '#ea580c' : '#111827' }}>
                        {isPointsOnlyModal
                          ? `🏆 ${ptsNeeded} Points`
                          : `SGD $${(Math.max(0, previewProduct.price_cents - (usePointsDiscount ? Math.min(previewProduct.price_cents, pointsBalance) : 0)) / 100).toFixed(2)}`}
                      </span>
                      <span style={{ fontSize: '0.82rem', color: '#ea580c', display: 'block', fontWeight: 600 }}>
                        Your Balance: {pointsBalance} pts
                      </span>
                    </div>
                    <div style={{ fontSize: '0.8rem', color: '#ea580c', display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
                      <Icon name="shield" size={16} /> Instant unlock
                    </div>
                  </div>

                  {!isPointsOnlyModal && previewProduct.price_cents > 0 && pointsBalance > 0 && (
                    <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', background: '#f8fafc', padding: '0.65rem 0.85rem', borderRadius: '8px', border: '1px solid #e2e8f0', marginBottom: '1rem', fontSize: '0.85rem', cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        checked={usePointsDiscount}
                        onChange={(e) => setUsePointsDiscount(e.target.checked)}
                        style={{ width: 'auto', margin: 0 }}
                      />
                      <span>
                        Apply <strong>{Math.min(previewProduct.price_cents, pointsBalance)} pts</strong> for{' '}
                        <strong>SGD ${(Math.min(previewProduct.price_cents, pointsBalance) / 100).toFixed(2)} off</strong>
                      </span>
                    </label>
                  )}

                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                    <button
                      type="button"
                      className={isPointsOnlyModal ? 'submit-btn' : 'btn-outline'}
                      style={isPointsOnlyModal
                        ? { width: '100%', padding: '0.75rem', fontSize: '1.02rem' }
                        : { width: '100%', padding: '0.7rem', fontSize: '0.98rem', borderColor: '#f97316', color: '#9a3412', fontWeight: 700 }}
                      disabled={busyIds.has(previewProduct.id) || pointsBalance < ptsNeeded}
                      onClick={() => handleRedeemPoints(previewProduct)}
                    >
                      {pointsBalance >= ptsNeeded
                        ? `🏆 Redeem with ${ptsNeeded} Points`
                        : `Need ${ptsNeeded - pointsBalance} more pts to redeem`}
                    </button>
                    {!isPointsOnlyModal && (
                      <button
                        type="button"
                        className="submit-btn"
                        style={{ width: '100%', padding: '0.75rem', fontSize: '1.02rem' }}
                        disabled={busyIds.has(previewProduct.id)}
                        onClick={() => handlePurchase(previewProduct)}
                      >
                        {busyIds.has(previewProduct.id)
                          ? 'Processing Order...'
                          : `Confirm & Pay (SGD $${(Math.max(0, previewProduct.price_cents - (usePointsDiscount ? Math.min(previewProduct.price_cents, pointsBalance) : 0)) / 100).toFixed(2)})`}
                      </button>
                    )}
                  </div>
                </>
              );
            })()}
          </div>
        </div>
      )}

      {/* PURCHASE SUCCESS MODAL */}
      {showPurchaseSuccess && (
        <div className="modal-overlay" onClick={() => setShowPurchaseSuccess(null)}>
          <div className="modal" style={{ maxWidth: '440px', textAlign: 'center' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ width: '56px', height: '56px', borderRadius: '50%', background: '#dcfce7', color: '#16a34a', display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 1rem auto' }}>
              <Icon name="check" size={30} />
            </div>
            <h2 style={{ margin: '0 0 0.5rem 0' }}>Item Unlocked!</h2>
            <p className="sub-text" style={{ marginBottom: '1.5rem' }}>
              <strong>{showPurchaseSuccess.title}</strong> has been added to your library.
            </p>
            <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center' }}>
              <button
                type="button"
                className="submit-btn"
                onClick={() => {
                  const p = showPurchaseSuccess;
                  setShowPurchaseSuccess(null);
                  setActiveReadingProduct(p);
                }}
              >
                Read / View Now
              </button>
              <button type="button" className="btn-outline" onClick={() => setShowPurchaseSuccess(null)}>
                Continue Shopping
              </button>
            </div>
          </div>
        </div>
      )}

      {/* RICH CONTENT READER VIEW (For Owned Products) */}
      {activeReadingProduct && (
        <div className="modal-overlay" onClick={() => setActiveReadingProduct(null)}>
          <div className="modal" style={{ maxWidth: '720px', maxHeight: '85vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', borderBottom: '1px solid #e5e7eb', paddingBottom: '1rem', marginBottom: '1.25rem' }}>
              <div>
                <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#ea580c', textTransform: 'uppercase' }}>
                  {getCategoryLabel(activeReadingProduct.type)}
                </span>
                <h2 style={{ margin: '0.25rem 0 0 0' }}>{activeReadingProduct.title}</h2>
              </div>
              <button type="button" className="btn-outline" style={{ padding: '0.25rem 0.6rem' }} onClick={() => setActiveReadingProduct(null)}>✕</button>
            </div>

            {/* Non-clinical banner */}
            <div style={{ background: '#fef3c7', color: '#92400e', padding: '0.6rem 0.85rem', borderRadius: '6px', fontSize: '0.85rem', marginBottom: '1.5rem' }}>
              Healthy360 Non-Clinical Notice: General lifestyle ideas only. Always verify ingredients and exercise pacing with your healthcare professional.
            </div>

            {/* Meal Plan Reader View */}
            {activeReadingProduct.type === 'meal_plan' && (
              <div>
                <h3 style={{ marginBottom: '1rem' }}>7-Day Meal Schedule</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                  {(activeReadingProduct.content?.days || []).map((day) => (
                    <div key={day.day} style={{ background: '#f9fafb', borderRadius: '8px', padding: '1rem', border: '1px solid #e5e7eb' }}>
                      <h4 style={{ margin: '0 0 0.5rem 0', color: '#9a3412' }}>Day {day.day}</h4>
                      <p style={{ margin: '0.35rem 0', fontSize: '0.95rem' }}><strong>🍳 Breakfast:</strong> {day.breakfast}</p>
                      <p style={{ margin: '0.35rem 0', fontSize: '0.95rem' }}><strong>🥗 Lunch:</strong> {day.lunch}</p>
                      <p style={{ margin: '0.35rem 0', fontSize: '0.95rem' }}><strong>🍲 Dinner:</strong> {day.dinner}</p>
                    </div>
                  ))}
                  {(!activeReadingProduct.content?.days || activeReadingProduct.content?.days.length === 0) && (
                    <div className="card">
                      <p>{activeReadingProduct.description}</p>
                      <p className="sub-text">{activeReadingProduct.content?.notes || 'Complete recipes included in PDF guide.'}</p>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Workout / Partner Program Reader View */}
            {(activeReadingProduct.type === 'workout_plan' || activeReadingProduct.type === 'partner_program') && (
              <div>
                <h3 style={{ marginBottom: '1rem' }}>Progressive Training Program</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                  {(activeReadingProduct.content?.weeks || []).map((week) => (
                    <div key={week.week} style={{ background: '#f9fafb', borderRadius: '8px', padding: '1rem', border: '1px solid #e5e7eb' }}>
                      <h4 style={{ margin: '0 0 0.5rem 0', color: '#9a3412' }}>Week {week.week}</h4>
                      <ul style={{ margin: '0.5rem 0 0 1.25rem', padding: 0, lineHeight: '1.6' }}>
                        {week.sessions.map((s, idx) => (
                          <li key={idx} style={{ margin: '0.35rem 0' }}>{s}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                  {(!activeReadingProduct.content?.weeks || activeReadingProduct.content?.weeks.length === 0) && (
                    <div className="card">
                      <p>{activeReadingProduct.description}</p>
                      <p className="sub-text">{activeReadingProduct.content?.notes || 'Detailed exercise cues included in program.'}</p>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Sponsor Perk / Voucher Redemption View */}
            {activeReadingProduct.type === 'partner_perk' && (
              <div>
                <div style={{ background: '#f5f3ff', border: '1.5px dashed #7c3aed', borderRadius: '12px', padding: '1.25rem', textAlign: 'center', marginBottom: '1.25rem' }}>
                  <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#6d28d9', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                    {activeReadingProduct.content?.partnerBadge || 'OFFICIAL SPONSOR VOUCHER'}
                  </div>
                  <div style={{ fontSize: '1.05rem', fontWeight: 700, color: '#1e1b4b', margin: '0.35rem 0 0.75rem 0' }}>
                    {activeReadingProduct.sponsor_name || activeReadingProduct.content?.sponsorName}
                  </div>
                  <div style={{ background: '#ffffff', border: '1px solid #ddd6fe', borderRadius: '8px', padding: '0.65rem 1rem', display: 'inline-block', fontSize: '1.35rem', fontWeight: 800, letterSpacing: '0.08em', color: '#4c1d95' }}>
                    {activeReadingProduct.content?.redeemCode || 'H360-PERK'}
                  </div>
                  <div style={{ marginTop: '0.75rem' }}>
                    <button
                      type="button"
                      className="btn-outline btn-sm"
                      onClick={() => {
                        navigator.clipboard?.writeText(activeReadingProduct.content?.redeemCode || '');
                        setMessage('Voucher code copied to clipboard!');
                      }}
                    >
                      Copy Redemption Code
                    </button>
                  </div>
                </div>
                <div style={{ fontSize: '0.9rem', color: '#374151', display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                  {activeReadingProduct.content?.locations && <div>📍 <strong>Locations:</strong> {activeReadingProduct.content.locations}</div>}
                  {activeReadingProduct.content?.validUntil && <div>📅 <strong>Valid Until:</strong> {activeReadingProduct.content.validUntil}</div>}
                  {activeReadingProduct.content?.terms && <div>ℹ️ <strong>Terms:</strong> {activeReadingProduct.content.terms}</div>}
                </div>
              </div>
            )}

            {/* Article Reader View */}
            {activeReadingProduct.type === 'article' && (
              <div style={{ lineHeight: '1.7', color: '#374151' }}>
                {(activeReadingProduct.content?.authorName || activeReadingProduct.content?.reading_time_minutes) && (
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '10px', padding: '0.75rem 1rem', marginBottom: '1.25rem' }}>
                    <div>
                      <div style={{ fontWeight: 700, fontSize: '0.92rem', color: '#0f172a' }}>
                        ✓ Reviewed by {activeReadingProduct.content?.authorName || 'Healthy360 Editorial Board'}
                      </div>
                      {activeReadingProduct.content?.authorCredentials && (
                        <div style={{ fontSize: '0.8rem', color: '#64748b' }}>
                          {activeReadingProduct.content.authorCredentials}
                        </div>
                      )}
                    </div>
                    {activeReadingProduct.content?.reading_time_minutes && (
                      <span style={{ fontSize: '0.78rem', fontWeight: 600, color: '#ea580c', background: '#fff7ed', padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                        {activeReadingProduct.content.reading_time_minutes} min read
                      </span>
                    )}
                  </div>
                )}

                <p style={{ fontSize: '1.1rem', fontWeight: 500, color: '#111827', marginBottom: '1.5rem' }}>
                  {activeReadingProduct.content?.summary || activeReadingProduct.description}
                </p>
                {(activeReadingProduct.content?.sections || []).map((sec, idx) => (
                  <div key={idx} style={{ marginBottom: '1.5rem' }}>
                    <h4 style={{ fontSize: '1.15rem', color: '#111827', margin: '0 0 0.5rem 0' }}>{sec.heading}</h4>
                    <p style={{ margin: 0 }}>{sec.body}</p>
                  </div>
                ))}

                {Array.isArray(activeReadingProduct.content?.references) && activeReadingProduct.content.references.length > 0 && (
                  <div style={{ marginTop: '1.75rem', paddingTop: '1rem', borderTop: '1px solid #e5e7eb' }}>
                    <h4 style={{ fontSize: '0.92rem', color: '#475569', textTransform: 'uppercase', letterSpacing: '0.04em', margin: '0 0 0.5rem 0' }}>
                      Peer-Reviewed References
                    </h4>
                    <ol style={{ margin: 0, paddingLeft: '1.25rem', fontSize: '0.82rem', color: '#64748b', lineHeight: 1.55 }}>
                      {activeReadingProduct.content.references.map((ref, idx) => (
                        <li key={idx} style={{ marginBottom: '0.35rem' }}>{ref}</li>
                      ))}
                    </ol>
                  </div>
                )}
              </div>
            )}

            <div style={{ marginTop: '2rem', textAlign: 'right' }}>
              <button type="button" className="submit-btn" onClick={() => setActiveReadingProduct(null)}>Done Reading</button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
