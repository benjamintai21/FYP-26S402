import Icon from './Icon';

export default function PdpaDataSplitInspector({ data, showLiveStats = false }) {
  if (!data) return null;

  const tiers = data.tiers || [];
  const safeguards = data.safeguards || [];
  const stats = data.liveComplianceStats || null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Encryption & Framework Banner */}
      <div
        style={{
          background: '#0b1b34',
          color: '#ffffff',
          padding: '1.15rem 1.25rem',
          borderRadius: '12px',
          display: 'flex',
          flexDirection: 'column',
          gap: '0.5rem',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.78rem', fontWeight: 700, letterSpacing: '0.04em', color: '#fdba74', textTransform: 'uppercase' }}>
          <Icon name="lock" size={15} /> {data.framework || 'Singapore PDPA Two-Tier Data Isolation'}
        </div>
        {data.encryption && (
          <div style={{ fontSize: '0.88rem', color: '#e2e8f0', lineHeight: 1.5 }}>
            <strong>Vault Encryption:</strong> {data.encryption.algorithm} · <strong>Scope:</strong> {data.encryption.scope}
          </div>
        )}
      </div>

      {/* Live Governance Metrics (Admin View) */}
      {showLiveStats && stats && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '0.85rem' }}>
          <div className="card" style={{ margin: 0, padding: '0.9rem', borderTop: '3px solid #dc2626' }}>
            <div style={{ fontSize: '0.72rem', textTransform: 'uppercase', fontWeight: 700, color: '#64748b' }}>Tier-1 Encrypted Vaults</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 800, color: '#0f172a', marginTop: '0.2rem' }}>{stats.tier1EncryptedHealthVaults}</div>
            <div style={{ fontSize: '0.75rem', color: '#475569' }}>Fernet AES-128 + HMAC-SHA256</div>
          </div>
          <div className="card" style={{ margin: 0, padding: '0.9rem', borderTop: '3px solid #0b1b34' }}>
            <div style={{ fontSize: '0.72rem', textTransform: 'uppercase', fontWeight: 700, color: '#64748b' }}>Tier-1 Identity Accounts</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 800, color: '#0f172a', marginTop: '0.2rem' }}>{stats.tier1IdentityAccounts}</div>
            <div style={{ fontSize: '0.75rem', color: '#475569' }}>Isolated from biometric logs</div>
          </div>
          <div className="card" style={{ margin: 0, padding: '0.9rem', borderTop: '3px solid #059669' }}>
            <div style={{ fontSize: '0.72rem', textTransform: 'uppercase', fontWeight: 700, color: '#64748b' }}>Tier-2 Pseudonymized</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 800, color: '#0f172a', marginTop: '0.2rem' }}>{stats.tier2PseudonymizedProfiles}</div>
            <div style={{ fontSize: '0.75rem', color: '#475569' }}>UUID pseudonym_token indexed</div>
          </div>
          <div className="card" style={{ margin: 0, padding: '0.9rem', borderTop: '3px solid #f97316' }}>
            <div style={{ fontSize: '0.72rem', textTransform: 'uppercase', fontWeight: 700, color: '#64748b' }}>k-Anonymity &amp; Leak Guard</div>
            <div style={{ fontSize: '1.2rem', fontWeight: 800, color: '#9a3412', marginTop: '0.2rem' }}>k &ge; {stats.kAnonymityThreshold}</div>
            <div style={{ fontSize: '0.75rem', color: '#475569' }}>Admin exposure: blocked</div>
          </div>
        </div>
      )}

      {/* Side-by-side Tier 1 Confidential vs Tier 2 Non-Confidential */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '1rem' }}>
        {tiers.map((tier) => {
          const isConfidential = tier.tier === 'tier_1_confidential';
          const accent = isConfidential ? '#b91c1c' : '#047857';
          const bgTint = isConfidential ? '#fef2f2' : '#ecfdf5';
          const borderCol = isConfidential ? '#fecaca' : '#a7f3d0';
          return (
            <section
              key={tier.tier}
              className="card"
              style={{
                margin: 0,
                border: `1.5px solid ${borderCol}`,
                background: '#ffffff',
                display: 'flex',
                flexDirection: 'column',
                gap: '0.85rem',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem' }}>
                <h3 style={{ margin: 0, fontSize: '1.05rem', color: '#0f172a' }}>{tier.name}</h3>
                <span
                  style={{
                    background: bgTint,
                    color: accent,
                    border: `1px solid ${borderCol}`,
                    padding: '0.2rem 0.55rem',
                    borderRadius: '999px',
                    fontSize: '0.72rem',
                    fontWeight: 700,
                    whiteSpace: 'nowrap',
                  }}
                >
                  {isConfidential ? 'CONFIDENTIAL' : 'NON-CONFIDENTIAL'}
                </span>
              </div>

              <div style={{ fontSize: '0.83rem', color: '#334155', lineHeight: 1.5 }}>
                <div><strong>Access Policy:</strong> {tier.accessPolicy}</div>
                <div style={{ marginTop: '0.25rem' }}><strong>Storage Controls:</strong> {tier.storageControls}</div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                {(tier.datasets || []).map((ds) => (
                  <div
                    key={ds.table}
                    style={{
                      background: '#f8fafc',
                      border: '1px solid #e2e8f0',
                      borderRadius: '8px',
                      padding: '0.65rem 0.75rem',
                      fontSize: '0.82rem',
                    }}
                  >
                    <div style={{ fontWeight: 700, color: '#0f172a' }}>
                      {ds.category} <code style={{ fontWeight: 500, color: '#475569' }}>({ds.table})</code>
                    </div>
                    <div style={{ color: '#334155', marginTop: '0.2rem' }}>
                      <strong>Fields:</strong> {(ds.fields || []).join(', ')}
                    </div>
                    <div style={{ color: '#64748b', marginTop: '0.2rem' }}>{ds.protection}</div>
                  </div>
                ))}
              </div>
            </section>
          );
        })}
      </div>

      {/* Technical Safeguards */}
      {safeguards.length > 0 && (
        <section className="card" style={{ margin: 0 }}>
          <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', color: '#0f172a' }}>Active PDPA Technical Safeguards</h3>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '0.75rem' }}>
            {safeguards.map((sg) => (
              <div key={sg.id} style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '0.7rem 0.85rem' }}>
                <div style={{ fontWeight: 700, fontSize: '0.86rem', color: '#0b1b34', marginBottom: '0.2rem' }}>{sg.label}</div>
                <div style={{ fontSize: '0.8rem', color: '#475569', lineHeight: 1.45 }}>{sg.detail}</div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
