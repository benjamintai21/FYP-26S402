import { Link } from 'react-router-dom';
import Icon from './Icon';

export default function Footer({ nativeApp = false }) {
  if (nativeApp) {
    return (
      <footer className="site-footer">
        Healthy360 • Non-clinical lifestyle guidance only •{' '}
        <Link to="/about">About &amp; Ethics</Link> •{' '}
        <Link to="/privacy">Privacy &amp; PDPA</Link>
      </footer>
    );
  }

  return (
    <footer className="site-footer site-footer-web">
      <div className="footer-inner">
        <div className="footer-grid">
          {/* Brand & Non-Clinical Mission */}
          <div className="footer-col footer-brand-col">
            <Link to="/" className="footer-brand">
              <span className="brand-mark"><Icon name="activity" size={18} /></span>
              <span className="brand-title">Healthy<span>360</span></span>
            </Link>
            <p className="footer-desc">
              Explainable AI platform for non-clinical lifestyle pacing, metabolic energy calibration, and privacy-preserving wellness insights.
            </p>
            <span className="footer-badge">
              <Icon name="shield" size={13} /> Singapore PDPA Compliant · Not Medical Advice
            </span>
          </div>

          {/* Platform & Portals */}
          <div className="footer-col">
            <h3>Platform &amp; Portals</h3>
            <ul>
              <li><Link to="/">Home Showcase</Link></li>
              <li><Link to="/marketplace">Explore Marketplace</Link></li>
              <li><Link to="/about">About &amp; XAI Ethics</Link></li>
              <li><Link to="/privacy">Privacy Policy (PDPA)</Link></li>
              <li><Link to="/business/login">Business Partner Portal</Link></li>
              <li><Link to="/admin/login">System Admin Console</Link></li>
            </ul>
          </div>

          {/* Contact Details */}
          <div className="footer-col">
            <h3>Contact &amp; Support</h3>
            <ul className="footer-contact-list">
              <li>
                <Icon name="mail" size={14} />
                <a href="mailto:support@healthy360.sg">support@healthy360.sg</a>
              </li>
              <li>
                <Icon name="user" size={14} />
                <a href="mailto:partners@healthy360.sg">partners@healthy360.sg</a>
              </li>
              <li>
                <Icon name="shield" size={14} />
                <a href="mailto:dpo@healthy360.sg">dpo@healthy360.sg (PDPA Officer)</a>
              </li>
              <li>
                <Icon name="compass" size={14} />
                <span>Singapore · CSIT-26-S4-03</span>
              </li>
            </ul>
          </div>

          {/* Social & Community Links */}
          <div className="footer-col">
            <h3>Connect With Us</h3>
            <p className="footer-social-note">Follow platform releases, explainability research, and community wellness events.</p>
            <div className="footer-socials" aria-label="Social media links">
              <a href="https://github.com" target="_blank" rel="noopener noreferrer" aria-label="Healthy360 GitHub" title="GitHub">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22" />
                </svg>
              </a>
              <a href="https://linkedin.com" target="_blank" rel="noopener noreferrer" aria-label="Healthy360 LinkedIn" title="LinkedIn">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z" />
                  <rect x="2" y="9" width="4" height="12" />
                  <circle cx="4" cy="4" r="2" />
                </svg>
              </a>
              <a href="https://instagram.com" target="_blank" rel="noopener noreferrer" aria-label="Healthy360 Instagram" title="Instagram">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <rect x="2" y="2" width="20" height="20" rx="5" ry="5" />
                  <path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z" />
                  <line x1="17.5" y1="6.5" x2="17.51" y2="6.5" />
                </svg>
              </a>
              <a href="https://youtube.com" target="_blank" rel="noopener noreferrer" aria-label="Healthy360 YouTube" title="YouTube">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M22.54 6.42a2.78 2.78 0 0 0-1.94-2C18.88 4 12 4 12 4s-6.88 0-8.6.46a2.78 2.78 0 0 0-1.94 2A29 29 0 0 0 1 11.75a29 29 0 0 0 .46 5.33A2.78 2.78 0 0 0 3.4 19c1.72.46 8.6.46 8.6.46s6.88 0 8.6-.46a2.78 2.78 0 0 0 1.94-2 29 29 0 0 0 .46-5.25 29 29 0 0 0-.46-5.33z" />
                  <polygon points="9.75 15.02 15.5 11.75 9.75 8.48 9.75 15.02" />
                </svg>
              </a>
            </div>
          </div>
        </div>

        <div className="footer-bottom">
          <span>© 2026 Healthy360 (CSIT-26-S4-03). Non-clinical lifestyle guidance only — not medical advice.</span>
          <div className="footer-bottom-links">
            <Link to="/about">Ethics &amp; XAI</Link>
            <span>•</span>
            <Link to="/privacy">PDPA Terms</Link>
            <span>•</span>
            <a href="mailto:support@healthy360.sg">Contact Support</a>
          </div>
        </div>
      </div>
    </footer>
  );
}
