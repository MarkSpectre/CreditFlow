import React from 'react'
import Navbar from './components/Navbar'
import Hero from './components/Hero'
import AboutUs from './components/AboutUs'
import Testimonials from './components/Testimonials'
import Login from './pages/login'
import Signup from './pages/Signup'
import UnderwriterLogin from './pages/UnderwriterLogin'
import BankAdminLogin from './pages/BankAdminLogin'
import PlatformAdminLogin from './pages/PlatformAdminLogin'
import ChangePassword from './pages/ChangePassword'
import PlatformAdminDashboard from './pages/PlatformAdminDashboard'
import BankAdminDashboard from './pages/BankAdminDashboard'
import BankSettings from './pages/BankSettings'
import Policies from './pages/Policies'
import Dashboard from './pages/Dashboard'
import Score from './pages/Score'
import Forecast from './pages/Forecast'
import Onboarding from './pages/Onboarding'
import Loan from './pages/Loan'
import Documents from './pages/Documents'
import LoanOfficerDashboard from './pages/LoanOfficerDashboard'
import Transactions from './pages/Transactions'
import Settings from './pages/Settings'
import ApplicationDetail from './pages/ApplicationDetail'
import AuditLog from './pages/AuditLog'
import Analytics from './pages/Analytics'
import PolicyModel from './pages/PolicyModel'
import OfficerPolicyAssistantPage from './pages/OfficerPolicyAssistantPage'
import OfficerComingSoon from './pages/OfficerComingSoon'
import ErrorBoundary from './components/ErrorBoundary'
import { useAuth, homeForRole } from './context/AuthContext'
import {
    Routes,
    Route,
    Navigate,
    useLocation
} from "react-router-dom";
import './index.css'

const OWNER_ROLES = ['BUSINESS_OWNER'];
const UNDERWRITER_ROLES = ['JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER'];
const UNDERWRITER_OR_BANK_ADMIN_ROLES = ['JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'BANK_ADMIN'];
const BANK_ADMIN_ROLES = ['BANK_ADMIN'];
const PLATFORM_ADMIN_ROLES = ['PLATFORM_ADMIN'];

function FullPageSpinner() {
  return (
    <div className="min-h-screen bg-[#0b0f19] flex items-center justify-center">
      <div className="w-10 h-10 rounded-full border-2 border-slate-700 border-t-[#26e6b6] animate-spin" />
    </div>
  );
}

function RequireRole({ roles, login, children }) {
  const { user } = useAuth();
  if (!user) return <Navigate to={login} replace />;
  return roles.includes(user.role) ? children : <Navigate to={login} replace />;
}

function RequireAuth({ children }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function GuestOnly({ children }) {
  const { user } = useAuth();
  if (user) return <Navigate to={homeForRole(user.role)} replace />;
  return children;
}

const OwnerRoute = ({ children }) => (
  <RequireRole roles={OWNER_ROLES} login="/login">{children}</RequireRole>
);
const UnderwriterRoute = ({ children }) => (
  <RequireRole roles={UNDERWRITER_ROLES} login="/underwriter/login">{children}</RequireRole>
);
const UnderwriterOrBankAdminRoute = ({ children }) => (
  <RequireRole roles={UNDERWRITER_OR_BANK_ADMIN_ROLES} login="/underwriter/login">{children}</RequireRole>
);
const BankAdminRoute = ({ children }) => (
  <RequireRole roles={BANK_ADMIN_ROLES} login="/bank-admin/login">{children}</RequireRole>
);
const PlatformAdminRoute = ({ children }) => (
  <RequireRole roles={PLATFORM_ADMIN_ROLES} login="/platform-admin/login">{children}</RequireRole>
);

function App() {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) return <FullPageSpinner />;

  // Forced password change: block every route until the user sets a new password.
  if (user?.must_change_password && location.pathname !== '/change-password') {
    return <Navigate to="/change-password" replace />;
  }

  // New business owners complete onboarding first; existing users go straight
  // to the dashboard (flag comes from the auth payload).
  if (
    user?.role === 'BUSINESS_OWNER' &&
    user?.onboarding_completed === false &&
    location.pathname !== '/onboarding'
  ) {
    return <Navigate to="/onboarding" replace />;
  }

  return (
    <ErrorBoundary><Routes>
      {/* Landing Page */}
      <Route path="/" element={
        <div className="min-h-screen bg-[#0b0f19]">
          <Navbar />
          <Hero />
          <AboutUs />
          <Testimonials />
        </div>
      } />

      {/* Authentication */}
      <Route path="/login" element={<GuestOnly><Login /></GuestOnly>} />
      <Route path="/signup" element={<GuestOnly><Signup /></GuestOnly>} />
      <Route path="/underwriter/login" element={<GuestOnly><UnderwriterLogin /></GuestOnly>} />
      <Route path="/bank-admin/login" element={<GuestOnly><BankAdminLogin /></GuestOnly>} />
      <Route path="/platform-admin/login" element={<GuestOnly><PlatformAdminLogin /></GuestOnly>} />
      <Route path="/change-password" element={<RequireAuth><ChangePassword /></RequireAuth>} />

      {/* Owner onboarding */}
      <Route path="/onboarding" element={<OwnerRoute><Onboarding /></OwnerRoute>} />

      {/* Loan Officer / Underwriter Console */}
      <Route path="/loan-officer-dashboard" element={<UnderwriterOrBankAdminRoute><LoanOfficerDashboard /></UnderwriterOrBankAdminRoute>} />
      <Route path="/loan-officer-dashboard/policy-assistant" element={<UnderwriterRoute><OfficerPolicyAssistantPage /></UnderwriterRoute>} />
      <Route path="/loan-officer-dashboard/policy-library" element={<UnderwriterRoute><OfficerComingSoon type="Policy Library" /></UnderwriterRoute>} />
      <Route path="/loan-officer-dashboard/ai-audit-log" element={<UnderwriterRoute><OfficerComingSoon type="AI Audit Log" /></UnderwriterRoute>} />
      <Route path="/applications/:id" element={<UnderwriterOrBankAdminRoute><ApplicationDetail /></UnderwriterOrBankAdminRoute>} />
      <Route path="/audit-log" element={<UnderwriterOrBankAdminRoute><AuditLog /></UnderwriterOrBankAdminRoute>} />
      <Route path="/analytics" element={<UnderwriterRoute><Analytics /></UnderwriterRoute>} />
      <Route path="/admin/policy-model" element={<UnderwriterRoute><PolicyModel /></UnderwriterRoute>} />

      {/* Business Owner Dashboard */}
      <Route path="/dashboard" element={<OwnerRoute><Dashboard /></OwnerRoute>} />
      <Route path="/dashboard/home" element={<OwnerRoute><Dashboard /></OwnerRoute>} />
      <Route path="/dashboard/transactions" element={<OwnerRoute><Transactions /></OwnerRoute>} />
      <Route path="/dashboard/score" element={<OwnerRoute><Score /></OwnerRoute>} />
      <Route path="/dashboard/forecast" element={<OwnerRoute><Forecast /></OwnerRoute>} />
      <Route path="/dashboard/loan" element={<OwnerRoute><Loan /></OwnerRoute>} />
      <Route path="/dashboard/documents" element={<OwnerRoute><Documents /></OwnerRoute>} />
      <Route path="/dashboard/settings" element={<OwnerRoute><Settings /></OwnerRoute>} />

      {/* Administration Consoles */}
      <Route path="/bank-admin" element={<BankAdminRoute><BankAdminDashboard /></BankAdminRoute>} />
      <Route path="/bank-admin/settings" element={<BankAdminRoute><BankSettings /></BankAdminRoute>} />
      <Route path="/bank-admin/policies" element={<BankAdminRoute><Policies scope="bank" /></BankAdminRoute>} />
      <Route path="/platform-admin" element={<PlatformAdminRoute><PlatformAdminDashboard /></PlatformAdminRoute>} />
      <Route path="/platform-admin/policies" element={<PlatformAdminRoute><Policies scope="platform" /></PlatformAdminRoute>} />

      {/* Fallback route */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes></ErrorBoundary>
  )
}

export default App
