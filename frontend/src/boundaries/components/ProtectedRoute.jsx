import { Navigate } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { homeForRole, MEMBER_ROLES } from '../../controls/roles';
import { isNativeApp } from '../../controls/platform';

export default function ProtectedRoute({ children, roles, requireOnboarded = true }) {
  const { user, loading } = useApp();
  const nativeApp = isNativeApp();
  if (loading) return <div className="loading">Loading...</div>;
  if (!user) {
    if (!nativeApp && roles.length === 1 && roles[0] === 'admin') {
      return <Navigate to="/admin/login" replace />;
    }
    if (!nativeApp && roles.length === 1 && roles[0] === 'business') {
      return <Navigate to="/business/login" replace />;
    }
    return <Navigate to="/login" replace />;
  }
  if (nativeApp && !MEMBER_ROLES.includes(user.role)) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to={homeForRole(user.role)} replace />;
  if ((requireOnboarded || MEMBER_ROLES.includes(user.role)) && !user.onboarded) {
    return <Navigate to="/onboarding" replace />;
  }
  return children;
}
