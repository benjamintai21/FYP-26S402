import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AppProvider } from './context/AppContext';
import { WorkoutProvider } from './context/WorkoutContext';
import WorkoutFullScreen from './components/workout/WorkoutFullScreen';
import WorkoutFloatingBar from './components/workout/WorkoutFloatingBar';
import WorkoutSummaryModal from './components/workout/WorkoutSummaryModal';
import Navbar from './components/Navbar';
import ProtectedRoute from './components/ProtectedRoute';
import HomePage from './pages/HomePage';
import AboutPage from './pages/AboutPage';
import PrivacyPage from './pages/PrivacyPage';
import LogInPage from './pages/LogInPage';
import RegisterPage from './pages/RegisterPage';
import OnboardingPage from './pages/OnboardingPage';
import Dashboard from './pages/Dashboard';
import LoggingPage from './pages/LoggingPage';
import CheckInPage from './pages/CheckInPage';
import ExplorerPage from './pages/ExplorerPage';
import BusinessPage from './pages/BusinessPage';
import AdminPage from './pages/AdminPage';
import ProfilePage from './pages/ProfilePage';
import ProfileEditPage from './pages/ProfileEditPage';
import DevResetPage from './pages/DevResetPage';
import GoalsPage from './pages/GoalsPage';
import MarketplacePage from './pages/MarketplacePage';
import SubscriptionPage from './pages/SubscriptionPage';
import PremiumPage from './pages/PremiumPage';
import StorePage from './pages/StorePage';
import MorePage from './pages/MorePage';
import FeedbackPage from './pages/FeedbackPage';
import ForgotPasswordPage from './pages/ForgotPasswordPage';
import ResetPasswordPage from './pages/ResetPasswordPage';
import { MEMBER_ROLES } from './roles';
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
              <Route path="/subscription" element={<ProtectedRoute roles={MEMBER_ROLES} requireOnboarded={false}><SubscriptionPage /></ProtectedRoute>} />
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
