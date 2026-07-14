import { useState } from "react";
import { BookOpenCheck, GraduationCap } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import { Notice } from "../components/Feedback.jsx";

export default function AuthPage() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ username: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (mode === "login") await login({ email: form.email, password: form.password });
      else await register(form);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-panel">
        <div className="auth-intro">
          <div className="brand-mark large"><GraduationCap size={28} /><span>课程学习助手</span></div>
          <h1>为每门课留出一张清晰的学习桌面</h1>
          <p>聚合资料、提问、回看引用，把复习节奏收进一个安静的工作台。</p>
          <div className="auth-preview-card">
            <BookOpenCheck size={22} />
            <div>
              <strong>今日学习焦点</strong>
              <span>机器学习 · 第 4 章资料已准备</span>
            </div>
          </div>
        </div>
        <form className="auth-card" onSubmit={submit}>
          <div className="segmented">
            <button type="button" className={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>登录</button>
            <button type="button" className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>注册</button>
          </div>
          {mode === "register" && (
            <label>用户名<input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} minLength={3} required /></label>
          )}
          <label>邮箱<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required /></label>
          <label>密码<input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} minLength={8} required /></label>
          {error && <Notice type="error">{error}</Notice>}
          <button className="primary-button" disabled={loading}>{loading ? "处理中..." : mode === "login" ? "进入工作台" : "创建账号"}</button>
        </form>
      </section>
    </main>
  );
}
