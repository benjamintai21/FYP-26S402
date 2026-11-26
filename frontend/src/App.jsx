import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AppProvider } from './controls/context/AppContext';
import { WorkoutProvider } from './controls/context/WorkoutContext';
import WorkoutFullScreen from './boundaries/components/workout/WorkoutFullScreen';
import WorkoutFloatingBar from './boundaries/components/workout/WorkoutFloatingBar';
import WorkoutSummaryModal from './boundaries/components/workout/WorkoutSummaryModal';
import Navbar from './boundaries/components/Navbar';
import ProtectedRoute from './boundaries/components/ProtectedRoute';
import HomePage from './boundaries/pages/HomePage';
import AboutPage from './boundaries/pages/AboutPage';
import PrivacyPage from './boundaries/pages/PrivacyPage';
import LogInPage from './boundaries/pages/LogInPage';
import RegisterPage from './boundaries/pages/RegisterPage';
import OnboardingPage from './boundaries/pages/OnboardingPage';
import Dashboard from './boundaries/pages/Dashboard';
import LoggingPage from './boundaries/pages/LoggingPage';
import CheckInPage from './boundaries/pages/CheckInPage';
import ExplorerPage from './boundaries/pages/ExplorerPage';
import BusinessPage from './boundaries/pages/BusinessPage';
import AdminPage from './boundaries/pages/AdminPage';
import ProfilePage from './boundaries/pages/ProfilePage';
import ProfileEditPage from './boundaries/pages/ProfileEditPage';
import DevResetPage from './boundaries/pages/DevResetPage';
import GoalsPage from './boundaries/pages/GoalsPage';
import MarketplacePage from './boundaries/pages/MarketplacePage';
import SubscriptionPage from './boundaries/pages/SubscriptionPage';
import PremiumPage from './boundaries/pages/PremiumPage';
import StorePage from './boundaries/pages/StorePage';
import MorePage from './boundaries/pages/MorePage';
import FeedbackPage from './boundaries/pages/FeedbackPage';
import ForgotPasswordPage from './boundaries/pages/ForgotPasswordPage';
import ResetPasswordPage from './boundaries/pages/ResetPasswordPage';
import { MEMBER_ROLES } from './controls/roles';
import './App.css';

export default function App() {
  return (
    <AppProvider>
      <WorkoutProvider>
        <BrowserRouter>
          <div className="app-root">
            <Navbar />
            {/* Global Workout Fullscreen HUD, Floating Background Widget, and Summary Modal */}
            <WorkoutFullScreen />
            <WorkoutFloatingBar />
            <WorkoutSummaryModal />

            <Routes>
              <Route path="/" element={<HomePage />} />
              <Route path="/about" element={<AboutPage />} />
              <Route path="/privacy" element={<PrivacyPage />} />
              <Route path="/marketplace" element={<MarketplacePage />} />
              <Route path="/login" element={<LogInPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />
              <Route path="/dev-reset" element={<DevResetPage />} />
              <Route path="/onboarding" element={<OnboardingPage />} />
              <Route path="/dashboard" element={<ProtectedRoute roles={MEMBER_ROLES}><Dashboard /></ProtectedRoute>} />
              <Route path="/log" element={<ProtectedRoute roles={MEMBER_ROLES}><LoggingPage /></ProtectedRoute>} />
              <Route path="/checkin" element={<ProtectedRoute roles={MEMBER_ROLES}><CheckInPage /></ProtectedRoute>} />
              <Route path="/explorer" element={<ProtectedRoute roles={MEMBER_ROLES}><ExplorerPage /></ProtectedRoute>} />
              <Route path="/feedback" element={<ProtectedRoute roles={MEMBER_ROLES}><FeedbackPage /></ProtectedRoute>} />
              <Route path="/goals" element={<ProtectedRoute roles={MEMBER_ROLES}><GoalsPage /></ProtectedRoute>} />
              <Route path="/subscription" element={<ProtectedRoute roles={MEMBER_ROLES}><SubscriptionPage /></ProtectedRoute>} />
              <Route path="/premium" element={<ProtectedRoute roles={['registered', 'premium']}><PremiumPage /></ProtectedRoute>} />
              <Route path="/store" element={<ProtectedRoute roles={['registered', 'premium']}><StorePage /></ProtectedRoute>} />
              <Route path="/rewards" element={<ProtectedRoute roles={['registered', 'premium']}><StorePage /></ProtectedRoute>} />
              <Route path="/business" element={<ProtectedRoute roles={['business']} requireOnboarded={false}><BusinessPage /></ProtectedRoute>} />
              <Route path="/admin" element={<ProtectedRoute roles={['admin']} requireOnboarded={false}><AdminPage /></ProtectedRoute>} />
              <Route path="/profile" element={<ProtectedRoute roles={['registered', 'premium', 'business']} requireOnboarded={false}><ProfilePage /></ProtectedRoute>} />
              <Route path="/profile/edit" element={<ProtectedRoute roles={['registered', 'premium', 'business']} requireOnboarded={false}><ProfileEditPage /></ProtectedRoute>} />
              <Route path="/more" element={<ProtectedRoute roles={['registered', 'premium', 'business', 'admin']} requireOnboarded={false}><MorePage /></ProtectedRoute>} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
            <footer className="site-footer">
              Healthy360 • Non-clinical lifestyle guidance only • Not medical advice • <a href="/about" style={{ color: 'inherit', textDecoration: 'underline' }}>About & Ethics</a> • <a href="/privacy" style={{ color: 'inherit', textDecoration: 'underline' }}>Privacy Policy & PDPA</a>
            </footer>
          </div>
        </BrowserRouter>
      </WorkoutProvider>
    </AppProvider>
  );
}
