import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getPrivacyClassification } from '../api';
import PdpaDataSplitInspector from '../components/PdpaDataSplitInspector';

export default function PrivacyPage() {
  const [classification, setClassification] = useState(null);

  useEffect(() => {
    let active = true;
    getPrivacyClassification()
      .then((res) => { if (active) setClassification(res); })
      .catch(() => {});
    return () => { active = false; };
  }, []);

  return (
    <main className="dashboard-container narrow">
      <header className="page-header">
        <h1>Privacy Policy &amp; PDPA Data Split</h1>
        <p>Healthy360 Two-Tier Confidential vs. Non-Confidential Data Architecture (Singapore PDPA v2.0)</p>
      </header>

      {classification && (
        <section style={{ marginBottom: '1.5rem' }}>
          <PdpaDataSplitInspector data={classification} />
        </section>
      )}

      <section className="card prose">
        <h2>1. Non-Clinical Disclaimer</h2>
        <p>
          Healthy360 provides non-clinical lifestyle guidance, habit tracking, and explainable AI insights.
          Self-reported health precautions (such as diabetes, hypertension, asthma, or joint sensitivity) are used
          strictly to apply conservative intensity and pacing guardrails. Healthy360 is not a medical provider and
          does not diagnose, treat, or replace professional medical advice. Always consult your licensed physician.
        </p>

        <h2>2. Confidential vs. Non-Confidential Data Separation</h2>
        <p>
          In accordance with the Singapore Personal Data Protection Act (PDPA), Healthy360 enforces a strict
          two-tier split between <strong>Tier-1 Confidential Data</strong> (identity PII, encrypted health precaution vaults,
          and raw personal biometrics) and <strong>Tier-2 Non-Confidential Data</strong> (coarse age/activity brackets,
          aggregated cohorts, community posts, and public catalog items).
        </p>
        <ul>
          <li>
            <strong>Identity Isolation:</strong> Account credentials reside in <code>users</code>, separated from numeric biometric logs.
          </li>
          <li>
            <strong>Encrypted Confidential Health Vault:</strong> Self-reported medical precautions are encrypted at rest
            with Fernet (AES-128-CBC + HMAC-SHA256) in <code>sensitive_health_profiles</code>, keyed solely by an opaque
            <code>pseudonym_token</code> with zero foreign key to <code>users</code>.
          </li>
          <li>
            <strong>API Boundary Leak Prevention:</strong> Business analytics, leaderboards, and standard Admin user endpoints
            automatically strip all Tier-1 confidential health attributes.
          </li>
          <li>
            <strong>Wearable Simulation &amp; Synthetic Separation:</strong> Simulated or test wearable logs are explicitly
            tagged (<code>is_simulated = true</code>) and excluded from all community leaderboards and business cohort analytics.
          </li>
        </ul>

        <h2>3. Consent &amp; Purpose of Processing</h2>
        <p>
          We collect and process your lifestyle data only with your explicit opt-in consent provided during registration
          or challenge participation:
        </p>
        <ul>
          <li>
            <strong>Daily Pacing &amp; XAI:</strong> To compute transparent TreeSHAP attributions and apply safe lifestyle
            guardrails aligned with your personal baseline and self-reported precautions.
          </li>
          <li>
            <strong>Opt-in Community &amp; Cohorts:</strong> Sharing data with business cohorts or community leaderboards is
            strictly voluntary and guarded by a minimum k-anonymity threshold (n &ge; 5 contributors).
          </li>
          <li>
            <strong>Withdrawal of Consent:</strong> You may opt out of cohort sharing, clear your health precautions,
            or leave challenges at any time directly from the app.
          </li>
        </ul>

        <h2>4. Data Retention and Security</h2>
        <p>
          All data in transit is protected using TLS/HTTPS. Passwords are salted and hashed with PBKDF2/SHA-256.
          Tier-1 health precautions are encrypted at rest with authenticated symmetric encryption. Session tokens
          are validated on every request and can be instantly revoked upon password changes or logout.
        </p>

        <h2>5. Contact &amp; Data Protection Officer</h2>
        <p>
          For questions regarding your personal data, data access requests, or policy inquiries, please contact our
          compliance team at <code>dpo@healthy360.local</code>.
        </p>

        <div style={{ marginTop: '2rem' }}>
          <Link to="/" className="btn-outline">Return to Home</Link>
        </div>
      </section>
    </main>
  );
}
