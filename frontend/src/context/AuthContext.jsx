import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { authApi, setUnauthorizedHandler, userApi } from "../api/client.js";
// 1. 创建 Context
const AuthContext = createContext(null);
// 2. 创建 Provider 组件管理状态
export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem("study_token"));
  const [user, setUser] = useState(() => {
    const raw = localStorage.getItem("study_user");
    return raw ? JSON.parse(raw) : null;
  });
  const [booting, setBooting] = useState(Boolean(token));
// ... 状态和方法
  function clearSession() {
    localStorage.removeItem("study_token");
    localStorage.removeItem("study_user");
    setToken(null);
    setUser(null);
  }

  useEffect(() => {
    setUnauthorizedHandler(clearSession);
  }, []);

  useEffect(() => {
    if (!token) {
      setBooting(false);
      return;
    }
    userApi.me()
      .then((profile) => {
        setUser(profile);
        localStorage.setItem("study_user", JSON.stringify(profile));
      })
      .catch(clearSession)
      .finally(() => setBooting(false));
  }, [token]);

  async function login(payload) {
    const data = await authApi.login(payload);
    localStorage.setItem("study_token", data.access_token);
    localStorage.setItem("study_user", JSON.stringify(data.user));
    setToken(data.access_token);
    setUser(data.user);
  }

  async function register(payload) {
    await authApi.register(payload);
    await login({ email: payload.email, password: payload.password });
  }

  async function logout() {
    try { await authApi.logout(); } catch (_) { /* local logout still succeeds */ }
    clearSession();
  }
  // 3. 通过 useMemo 缓存 value，避免不必要重渲染
  const value = useMemo(() => ({ token, user, setUser, booting, login, register, logout }), [token, user, booting]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
// 4. 创建自定义 Hook 方便使用
export function useAuth() {
  return useContext(AuthContext);
}
