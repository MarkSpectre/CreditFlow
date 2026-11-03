import React from 'react'
import Navbar from './components/Navbar'
import Hero from './components/Hero'
import AboutUs from './components/AboutUs'
import Testimonials from './components/Testimonials'
import Login from './pages/login' 
import Dashboard from './pages/Dashboard'
import Score from './pages/Score'
import Forecast from './pages/Forecast'
import Onboarding from './pages/Onboarding'
import Loan from './pages/Loan'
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
import {
    BrowserRouter as Router,
    Routes,
    Route,
    Navigate
} from "react-router-dom";
import './index.css'

function OfficerRoute({ children }) {
  const raw = localStorage.getItem('user_profile');
  let user = null;
  try {
    user = raw ? JSON.parse(raw) : null;
  } catch {
    localStorage.removeItem('user_profile');
  }
  const officerRoles = ['loan_officer', 'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'ADMIN'];
  if (!user) return <Navigate to="/" replace />;
  return officerRoles.includes(user.role) ? children : <Navigate to="/dashboard" replace />;
}

function OwnerRoute({ children }) {
  const raw = localStorage.getItem('user_profile');
  let user = null;
  try {
    user = raw ? JSON.parse(raw) : null;
  } catch {
    localStorage.removeItem('user_profile');
  }
  const ownerRoles = ['business_owner', 'owner'];
  if (!user) return <Navigate to="/" replace />;
  return ownerRoles.includes(user.role) ? children : <Navigate to="/loan-officer-dashboard" replace />;
}

function LoginRoute() {
  const raw = localStorage.getItem('user_profile');
  let user = null;
  try {
    user = raw ? JSON.parse(raw) : null;
  } catch {
    localStorage.removeItem('user_profile');
  }

  if (localStorage.getItem('token') && user) {
    const target = user.role === 'loan_officer'
      ? '/loan-officer-dashboard'
      : user.onboarding_completed ? '/dashboard' : '/onboarding';
    return <Navigate to={target} replace />;
  }

  return <Login />;
}

function App() {
  return (
    <Router>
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

        {/* Authentication & Onboarding */}
        <Route path="/login" element={<LoginRoute />} />
        <Route path="/onboarding" element={<Onboarding />} />

        {/* Loan Officer Dashboard */}
        <Route path="/loan-officer-dashboard" element={<OfficerRoute><LoanOfficerDashboard /></OfficerRoute>} />
        <Route path="/loan-officer-dashboard/policy-assistant" element={<OfficerRoute><OfficerPolicyAssistantPage /></OfficerRoute>} />
        <Route path="/loan-officer-dashboard/policy-library" element={<OfficerRoute><OfficerComingSoon type="Policy Library" /></OfficerRoute>} />
        <Route path="/loan-officer-dashboard/ai-audit-log" element={<OfficerRoute><OfficerComingSoon type="AI Audit Log" /></OfficerRoute>} />
        <Route path="/applications/:id" element={<OfficerRoute><ApplicationDetail /></OfficerRoute>} />
        <Route path="/audit-log" element={<AuditLog />} />
        <Route path="/analytics" element={<Analytics />} />
        <Route path="/admin/policy-model" element={<PolicyModel />} />

        {/* Dynamic Fintech Dashboard Pages for Business Owners */}
        <Route path="/dashboard" element={<OwnerRoute><Dashboard /></OwnerRoute>} />
        <Route path="/dashboard/home" element={<OwnerRoute><Dashboard /></OwnerRoute>} />
        <Route path="/dashboard/transactions" element={<OwnerRoute><Transactions /></OwnerRoute>} />
        <Route path="/dashboard/score" element={<OwnerRoute><Score /></OwnerRoute>} />
        <Route path="/dashboard/forecast" element={<OwnerRoute><Forecast /></OwnerRoute>} />
        <Route path="/dashboard/loan" element={<OwnerRoute><Loan /></OwnerRoute>} />
        <Route path="/dashboard/settings" element={<OwnerRoute><Settings /></OwnerRoute>} />
        
        {/* Fallback route */}
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes></ErrorBoundary>
    </Router>
  )
}

export default App