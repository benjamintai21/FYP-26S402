import { Navigate } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { homeForRole, MEMBER_ROLES } from '../../controls/roles';

export default function ProtectedRoute({ children, roles, requireOnboarded = true }) {
  const { user, loading } = useApp();
  if (loading) return <div className="loading">Loading...</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to={homeForRole(user.role)} replace />;
  if ((requireOnboarded || MEMBER_ROLES.includes(user.role)) && !user.onboarded) {
    return <Navigate to="/onboarding" replace />;
  }
  return children;
}
