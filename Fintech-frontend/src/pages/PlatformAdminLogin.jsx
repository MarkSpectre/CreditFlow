import React from 'react';
import { Link } from 'react-router-dom';
import PortalLogin from '../components/PortalLogin';
import { useAuth } from '../context/AuthContext';

function PlatformAdminLogin() {
  const { loginPlatformAdmin } = useAuth();

  return (
    <PortalLogin
      heading="Platform Admin Login"
      subtitle="Sign in to manage banks on the platform"
      emailLabel="Admin email"
      emailPlaceholder="admin@creditflow.com"
      submitLabel="Sign in"
      onSubmit={(email, password) => loginPlatformAdmin(email, password)}
      footer={
        <p className="text-[11px] text-slate-500 text-center">
          <Link to="/login" className="hover:text-slate-300">Business owner login</Link>
        </p>
      }
    />
  );
}

export default PlatformAdminLogin;
