import React, {
  createContext, useCallback, useContext, useEffect, useMemo, useState,
} from 'react';
import { useNavigate } from 'react-router-dom';
import api, {
  refreshSession, setAccessToken, setAuthFailureHandler,
} from '../lib/api';

const AuthContext = createContext(null);

export const HOME_BY_ROLE = {
  BUSINESS_OWNER: '/dashboard',
  JUNIOR_UNDERWRITER: '/loan-officer-dashboard',
  SENIOR_UNDERWRITER: '/loan-officer-dashboard',
  BANK_ADMIN: '/bank-admin',
  PLATFORM_ADMIN: '/platform-admin',
};

export const LOGIN_BY_ROLE = {
  BUSINESS_OWNER: '/login',
  JUNIOR_UNDERWRITER: '/underwriter/login',
  SENIOR_UNDERWRITER: '/underwriter/login',
  BANK_ADMIN: '/bank-admin/login',
  PLATFORM_ADMIN: '/platform-admin/login',
};

export const homeForRole = (role) => HOME_BY_ROLE[role] || '/login';
export const loginForRole = (role) => LOGIN_BY_ROLE[role] || '/login';

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  const applyAuth = useCallback((data) => {
    setAccessToken(data.access);
    setUser(data.user);
    return data.user;
  }, []);

  const clearAuth = useCallback(() => {
    setAccessToken(null);
    setUser(null);
  }, []);

  // When a request can neither be authenticated nor refreshed, drop the
  // session and send the user to their role's login page.
  useEffect(() => {
    setAuthFailureHandler(() => {
      clearAuth();
      navigate(loginForRole(user?.role), { replace: true });
    });
  }, [user, navigate, clearAuth]);

  // Restore the session on first load using the httpOnly refresh cookie.
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const { data } = await refreshSession();
        if (active) applyAuth(data);
      } catch {
        if (active) clearAuth();
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, [applyAuth, clearAuth]);

  const requestLogin = useCallback(async (endpoint, payload) => {
    const { data } = await api.post(endpoint, payload);
    applyAuth(data);
    return data.user;
  }, [applyAuth]);

  const signupOwner = useCallback(
    (email, password) => requestLogin('/api/auth/owner/signup/', { email, password }),
    [requestLogin],
  );
  const loginOwner = useCallback(
    (email, password) => requestLogin('/api/auth/owner/login/', { email, password }),
    [requestLogin],
  );
  const loginOwnerGoogle = useCallback(
    (credential) => requestLogin('/api/auth/owner/google/', { credential }),
    [requestLogin],
  );
  const loginUnderwriter = useCallback(
    (email, password) => requestLogin('/api/auth/underwriter/login/', { email, password }),
    [requestLogin],
  );
  const loginBankAdmin = useCallback(
    (email, password) => requestLogin('/api/auth/bank-admin/login/', { email, password }),
    [requestLogin],
  );
  const loginPlatformAdmin = useCallback(
    (email, password) => requestLogin('/api/auth/platform-admin/login/', { email, password }),
    [requestLogin],
  );

  const logout = useCallback(async () => {
    try {
      await api.post('/api/auth/logout/');
    } catch {
      // Ignore network/expired-session errors on logout.
    }
    clearAuth();
    navigate('/', { replace: true });
  }, [clearAuth, navigate]);

  const changePassword = useCallback(async (currentPassword, newPassword) => {
    const { data } = await api.post('/api/auth/change-password/', {
      current_password: currentPassword,
      new_password: newPassword,
    });
    applyAuth(data);
    return data.user;
  }, [applyAuth]);

  const value = useMemo(() => ({
    user,
    loading,
    setUser,
    signupOwner,
    loginOwner,
    loginOwnerGoogle,
    loginUnderwriter,
    loginBankAdmin,
    loginPlatformAdmin,
    changePassword,
    logout,
  }), [
    user, loading, signupOwner, loginOwner, loginOwnerGoogle, loginUnderwriter,
    loginBankAdmin, loginPlatformAdmin, changePassword, logout,
  ]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider');
  return ctx;
}
