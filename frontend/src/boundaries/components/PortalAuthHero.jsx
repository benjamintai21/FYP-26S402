import { Link } from 'react-router-dom';
import Icon from './Icon';

const HERO_CONTENT = {
  member: {
    badge: 'EXPLAINABLE WELLNESS HUB',
    badgeClass: 'portal-hero-badge member',
    title: 'Personalized movement & recovery backed by transparent AI.',
    subtitle:
      'Daily activity plans, TreeSHAP feature breakdowns, calibrated BMR/TDEE energy tracking, and community challenges under strict PDPA privacy controls.',
    highlights: [
      {
        icon: 'sparkles',
        title: 'XGBoost + TreeSHAP Guidance',
        desc: 'Inspect plain-English drivers and interactive What-If recourse sliders behind every recommendation.',
      },
      {
        icon: 'flame',
        title: 'Calibrated Metabolic & Workout Tracking',
        desc: 'Mifflin–St Jeor BMR, 14-day adaptive TDEE calibration, and Keytel/ACSM exercise burn calculations.',
      },
      {
        icon: 'shield',
        title: 'PDPA Pseudonymized & Non-Clinical',
        desc: 'Your biometric vectors stay isolated behind pseudonym tokens with full consent and opt-out controls.',
      },
    ],
    pills: ['≤ 2.0s XAI Explanations', 'PDPA Privacy-by-Design', 'Web & Android App'],
    altPrompt: 'Want to try live feature explanations before signing in?',
    altLink: '/explorer',
    altLabel: 'Try What-If Explorer →',
  },
  business: {
    badge: 'WELLNESS PARTNER STUDIO',
    badgeClass: 'portal-hero-badge business',
    title: 'Grow your wellness community with transparent insights.',
    subtitle:
      'Publish classes, fitness workshops, partner rewards, and step challenges on Healthy360—backed by privacy-preserving cohort analytics.',
    highlights: [
      {
        icon: 'calendar',
        title: 'Services, Events & Attendee Tracking',
        desc: 'Manage schedules, capacity limits, bookings, and instant reschedule notices.',
      },
      {
        icon: 'chart',
        title: 'k-Anonymous Cohort Analytics (k ≥ 5)',
        desc: 'View aggregated client activity trends and export CSV/PDF impact summaries without exposing PII.',
      },
      {
        icon: 'trophy',
        title: 'Sponsored Rewards & Challenges',
        desc: 'Launch step or active-minute challenges and publish partner vouchers in Healthy360 Rewards.',
      },
    ],
    pills: ['k ≥ 5 Anonymity Gate', 'PDPA Pseudonymized', 'CSV & PDF Reporting'],
    altPrompt: 'Explore what members see in the live marketplace:',
    altLink: '/marketplace',
    altLabel: 'Browse Public Marketplace →',
  },
  admin: {
    badge: 'PLATFORM GOVERNANCE CONSOLE',
    badgeClass: 'portal-hero-badge admin',
    title: 'Audit algorithmic fairness, content quality & platform SLAs.',
    subtitle:
      'Centralized web console for RBAC account lifecycle moderation, Fairlearn demographic parity checks, expert article review, and live subscription plan pricing.',
    highlights: [
      {
        icon: 'shield',
        title: 'Fairlearn Parity Auditing',
        desc: 'Measure demographic parity difference and disparate impact across age brackets and activity tiers.',
      },
      {
        icon: 'sliders',
        title: '3-State Account & Plan Governance',
        desc: 'Search accounts, suspend or deactivate access with instant token revocation, and update Core/Plus pricing.',
      },
      {
        icon: 'activity',
        title: 'Inference Latency & Audit Telemetry',
        desc: 'Monitor XGBoost + TreeSHAP latency logs (≤ 2.0s ceiling), median imputation events, and public feedback.',
      },
    ],
    pills: ['≤ 2.0s Inference SLA', 'Fairlearn Parity Checks', 'Non-Clinical Guardrails'],
    altPrompt: 'Review our published methodology and privacy guarantees:',
    altLink: '/about',
    altLabel: 'About & XAI Ethics →',
  },
};

export default function PortalAuthHero({ portal = 'business' }) {
  const cfg = HERO_CONTENT[portal] || HERO_CONTENT.business;

  return (
    <section className={`portal-hero-panel portal-hero-${portal}`} aria-label={`${portal} portal overview`}>
      <span className={cfg.badgeClass}>{cfg.badge}</span>
      <h1 className="portal-hero-title">{cfg.title}</h1>
      <p className="portal-hero-subtitle">{cfg.subtitle}</p>

      <div className="portal-hero-list">
        {cfg.highlights.map((item) => (
          <div className="portal-hero-item" key={item.title}>
            <div className="portal-hero-item-icon">
              <Icon name={item.icon} size={18} />
            </div>
            <div>
              <strong>{item.title}</strong>
              <p>{item.desc}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="portal-hero-pills">
        {cfg.pills.map((pill) => (
          <span className="portal-hero-pill" key={pill}>
            <Icon name="check" size={13} /> {pill}
          </span>
        ))}
      </div>

      <div className="portal-hero-footer-link">
        <span>{cfg.altPrompt}</span>{' '}
        <Link to={cfg.altLink}>{cfg.altLabel}</Link>
      </div>
    </section>
  );
}
