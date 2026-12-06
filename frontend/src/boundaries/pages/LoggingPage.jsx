import { Navigate, useSearchParams } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { isNativeApp } from '../../controls/platform';
import ActivityLog from '../components/ActivityLog';
import Icon from '../components/Icon';

export default function LoggingPage() {
  const { error } = useApp();
  const [searchParams] = useSearchParams();
  const nativeApp = isNativeApp();

  if (searchParams.get('tab') === 'biometrics') {
    return <Navigate to="/checkin" replace />;
  }

  return (
    <main className="dashboard-container narrow" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <header className="page-header" style={{ marginBottom: 0 }}>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#ecfdf5', color: '#065f46', padding: '0.25rem 0.75rem', borderRadius: '999px', fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.5rem' }}>
          <Icon name="activity" size={14} /> Workout Studio
        </div>
        <h1 style={{ margin: 0, fontSize: '2rem' }}>Workout Tracker & Calendar</h1>
        <p className="sub-text">
          {nativeApp
            ? 'Record live workouts, log completed sessions, and review your activity calendar.'
            : 'Enter workouts manually, upload completed workout files, and review your activity calendar.'}
        </p>
      </header>

      {error && (
        <div className="alert-error" role="alert">
          <strong>Backend Connection Notice:</strong> {error}. Ensure <code>python app.py</code> is running in <code>backend/</code>.
        </div>
      )}

      <ActivityLog />
    </main>
  );
}
