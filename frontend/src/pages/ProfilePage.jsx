import { useEffect, useState } from "react";
import { BarChart3, BookOpen, FileText, MessageSquareText, Save, UserRound } from "lucide-react";
import { userApi } from "../api/client.js";
import { EmptyState, LoadingLine, Notice } from "../components/Feedback.jsx";
import { useAuth } from "../context/AuthContext.jsx";

export default function ProfilePage() {
  const { user, setUser } = useAuth();
  const [profile, setProfile] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [form, setForm] = useState({ username: "", avatar_url: "" });
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");

  async function load() {
    setLoading(true);
    try {
      const [me, board] = await Promise.all([userApi.me(), userApi.dashboard()]);
      setProfile(me);
      setDashboard(board);
      setForm({ username: me.username || "", avatar_url: me.avatar_url || "" });
    } catch (err) {
      setNotice(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  async function save(event) {
    event.preventDefault();
    try {
      const updated = await userApi.updateMe(form);
      const nextUser = { ...user, ...updated };
      setUser(nextUser);
      localStorage.setItem("study_user", JSON.stringify(nextUser));
      setNotice("个人信息已更新");
      await load();
    } catch (err) {
      setNotice(err.message);
    }
  }

  if (loading) return <LoadingLine />;

  return (
    <section className="page-grid profile-page">
      <div className="panel wide-panel">
        <div className="section-heading"><div><span className="eyebrow">Profile</span><h2>个人中心</h2></div><UserRound size={20} /></div>
        {notice && <Notice type={notice.includes("已") ? "success" : "error"}>{notice}</Notice>}
        <div className="profile-hero">
          <div className="avatar">{profile?.avatar_url ? <img src={profile.avatar_url} alt="avatar" /> : <UserRound size={34} />}</div>
          <div><h3>{profile?.username}</h3><p>{profile?.email}</p><span>{profile?.role || "student"}</span></div>
        </div>
        <form className="stack-form profile-form" onSubmit={save}>
          <label>用户名<input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></label>
          <label>头像 URL<input value={form.avatar_url} onChange={(e) => setForm({ ...form, avatar_url: e.target.value })} /></label>
          <button className="primary-button"><Save size={17} />保存资料</button>
        </form>
      </div>
      <aside className="panel side-panel">
        <div className="section-heading compact"><div><span className="eyebrow">Dashboard</span><h2>学习概览</h2></div><BarChart3 size={18} /></div>
        <div className="stats-grid">
          <Stat icon={BookOpen} label="课程" value={dashboard?.active_courses || 0} />
          <Stat icon={FileText} label="资料" value={dashboard?.total_materials || 0} />
          <Stat icon={MessageSquareText} label="对话" value={dashboard?.total_conversations || 0} />
          <Stat icon={BarChart3} label="待办" value={dashboard?.pending_tasks || 0} />
        </div>
        <div className="task-list">
          <h3>今日任务</h3>
          {dashboard?.today_tasks?.length ? dashboard.today_tasks.map((task) => (
            <div className="task-card" key={task.id}><span className={`priority ${task.priority}`}></span><div><strong>{task.title}</strong><span>{task.course_name}</span></div></div>
          )) : <EmptyState icon={BarChart3} title="今日没有待办">保持节奏就好。</EmptyState>}
        </div>
      </aside>
    </section>
  );
}

function Stat({ icon: Icon, label, value }) {
  return <div className="stat-card"><Icon size={17} /><strong>{value}</strong><span>{label}</span></div>;
}
