import { BookOpen, FileText, ListTodo, MessageSquareText, NotebookTabs, UserRound, LogOut, GraduationCap } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useCourses } from "../context/CourseContext.jsx";

const navItems = [
  { to: "/courses", label: "课程", icon: BookOpen },
  { to: "/materials", label: "资料", icon: FileText },
  { to: "/chat", label: "对话", icon: MessageSquareText },
  { to: "/plans", label: "计划", icon: NotebookTabs },
  { to: "/tasks", label: "任务", icon: ListTodo },
  { to: "/profile", label: "个人", icon: UserRound },
];

export default function AppLayout() {
  const { user, logout } = useAuth();
  const { courses, currentCourse, setCurrentCourse } = useCourses();

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand-mark"><GraduationCap size={24} /><span>课程学习助手</span></div>
        <nav className="nav-list">
          {navItems.map((item) => (
            <NavLink key={item.to} to={item.to} className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}>
              <item.icon size={18} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-note">
          <span>当前课程</span>
          <strong>{currentCourse?.name || "待创建课程"}</strong>
        </div>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <span className="eyebrow">Learning Workspace</span>
            <h1>把课程资料整理成可提问、可规划的学习空间</h1>
          </div>
          <div className="topbar-actions">
            <select value={currentCourse?.id || ""} onChange={(event) => setCurrentCourse(event.target.value)} aria-label="选择当前课程">
              <option value="">选择课程</option>
              {courses.map((course) => <option key={course.id} value={course.id}>{course.name}</option>)}
            </select>
            <div className="user-pill"><UserRound size={16} />{user?.username || "同学"}</div>
            <button className="icon-button" onClick={logout} title="退出登录"><LogOut size={18} /></button>
          </div>
        </header>
        <Outlet />
      </main>
    </div>
  );
}

