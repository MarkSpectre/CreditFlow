import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { GoogleLogin } from '@react-oauth/google';
import PortalLogin from '../components/PortalLogin';
import { useAuth } from '../context/AuthContext';

function Login() {
  const { loginOwner, loginOwnerGoogle } = useAuth();
  const [googleError, setGoogleError] = useState('');

  const handleGoogleSuccess = async (credentialResponse) => {
    setGoogleError('');
    try {
      await loginOwnerGoogle(credentialResponse.credential);
    } catch (err) {
      const detail = err?.response?.data?.error;
      setGoogleError(
        typeof detail === 'object' && detail?.message
          ? detail.message
          : 'Google sign-in failed. Please try again.'
      );
    }
  };

  return (
    <PortalLogin
      heading="Welcome to CreditFlow"
      subtitle="Sign in to your business owner account"
      emailLabel="Business email"
      emailPlaceholder="owner@company.com"
      submitLabel="Sign in as Business Owner"
      onSubmit={(email, password) => loginOwner(email, password)}
      footer={
        <div className="w-full text-center space-y-2">
          <p className="text-xs text-slate-400">
            New to CreditFlow?{' '}
            <Link to="/signup" className="text-[#26e6b6] font-semibold hover:underline">
              Create an account
            </Link>
          </p>
          <p className="text-[11px] text-slate-500">
            <Link to="/underwriter/login" className="hover:text-slate-300">Underwriter login</Link>
            <span className="mx-2">·</span>
            <Link to="/bank-admin/login" className="hover:text-slate-300">Bank admin login</Link>
            <span className="mx-2">·</span>
            <Link to="/platform-admin/login" className="hover:text-slate-300">Platform admin login</Link>
          </p>
        </div>
      }
    >
      <div className="pt-1 flex flex-col items-center gap-2">
        <GoogleLogin
          onSuccess={handleGoogleSuccess}
          onError={() => setGoogleError('Google sign-in was cancelled or failed. Please try again.')}
          theme="filled_black"
          shape="pill"
          text="continue_with"
        />
        {googleError && <p className="text-xs text-red-400">{googleError}</p>}
      </div>
    </PortalLogin>
  );
}

export default Login;
