import React from 'react';
import { Link } from 'react-router-dom';
import PortalLogin from '../components/PortalLogin';
import { useAuth } from '../context/AuthContext';

function Signup() {
  const { signupOwner } = useAuth();

  return (
    <PortalLogin
      heading="Create your CreditFlow account"
      subtitle="Sign up as a business owner"
      emailLabel="Business email"
      emailPlaceholder="owner@company.com"
      submitLabel="Create account"
      onSubmit={(email, password) => signupOwner(email, password)}
      footer={
        <p className="text-xs text-slate-400 text-center">
          Already have an account?{' '}
          <Link to="/login" className="text-[#26e6b6] font-semibold hover:underline">
            Sign in
          </Link>
        </p>
      }
    />
  );
}

export default Signup;
