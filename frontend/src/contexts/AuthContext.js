import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react';
import axios from 'axios';

const AuthContext = createContext();

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
};

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Configure axios to always send the httpOnly session cookie.
// The session lives only in the httpOnly cookie set by the backend
// (see /auth/admin/login) — it is never stored in localStorage/sessionStorage,
// so it can't be read or exfiltrated by injected/third-party JS (XSS).
axios.defaults.withCredentials = true;

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const checkAuth = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/auth/me`);
      setUser(data);
    } catch (error) {
      setUser(false);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  const adminLogin = useCallback(async (email, password) => {
    const { data } = await axios.post(
      `${API}/auth/admin/login`,
      { email, password }
    );
    setUser(data);
    return data;
  }, []);

  const participantLogin = useCallback(async (cedula) => {
    const { data } = await axios.post(
      `${API}/auth/participant/login`,
      { cedula }
    );
    return data;
  }, []);

  const logout = useCallback(async () => {
    try {
      await axios.post(`${API}/auth/logout`, {});
    } catch (error) {
      console.error('Logout error:', error);
    }
    setUser(false);
  }, []);

  const contextValue = useMemo(
    () => ({ user, loading, adminLogin, participantLogin, logout, setUser }),
    [user, loading, adminLogin, participantLogin, logout]
  );

  return (
    <AuthContext.Provider value={contextValue}>
      {children}
    </AuthContext.Provider>
  );
};
