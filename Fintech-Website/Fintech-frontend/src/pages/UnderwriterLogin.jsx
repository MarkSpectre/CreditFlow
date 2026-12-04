import React from 'react';
import { Link } from 'react-router-dom';
import PortalLogin from '../components/PortalLogin';
import { useAuth } from '../context/AuthContext';

function UnderwriterLogin() {
  const { loginUnderwriter } = useAuth();

  return (
    <PortalLogin
      heading="Underwriter Login"
      subtitle="Sign in to the underwriting console"
      emailLabel="Work email"
      emailPlaceholder="officer@bank.com"
      submitLabel="Sign in"
      onSubmit={(email, password) => loginUnderwriter(email, password)}
      footer={
        <p className="text-[11px] text-slate-500 text-center">
          <Link to="/login" className="hover:text-slate-300">Business owner login</Link>
        </p>
      }
    />
  );
}

export default UnderwriterLogin;
