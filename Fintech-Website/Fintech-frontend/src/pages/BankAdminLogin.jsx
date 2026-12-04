import React from 'react';
import { Link } from 'react-router-dom';
import PortalLogin from '../components/PortalLogin';
import { useAuth } from '../context/AuthContext';

function BankAdminLogin() {
  const { loginBankAdmin } = useAuth();

  return (
    <PortalLogin
      heading="Bank Admin Login"
      subtitle="Sign in to manage your bank's staff"
      emailLabel="Work email"
      emailPlaceholder="admin@bank.com"
      submitLabel="Sign in"
      onSubmit={(email, password) => loginBankAdmin(email, password)}
      footer={
        <p className="text-[11px] text-slate-500 text-center">
          <Link to="/login" className="hover:text-slate-300">Business owner login</Link>
        </p>
      }
    />
  );
}

export default BankAdminLogin;
