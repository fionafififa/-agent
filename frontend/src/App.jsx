import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./context/AuthContext.jsx";
import AppLayout from "./layouts/AppLayout.jsx";
import AuthPage from "./pages/AuthPage.jsx";
import CoursesPage from "./pages/CoursesPage.jsx";
import MaterialsPage from "./pages/MaterialsPage.jsx";
import ChatPage from "./pages/ChatPage.jsx";
import PlansPage from "./pages/PlansPage.jsx";
import TasksPage from "./pages/TasksPage.jsx";
import ProfilePage from "./pages/ProfilePage.jsx";

function ProtectedRoute({ children }) {
  const { token, booting } = useAuth();
  if (booting) return <div className="app-loading">正在打开学习工作台...</div>;
  if (!token) return <Navigate to="/auth" replace />;
  return children;
}

export default function App() {
  const { token } = useAuth();

  return (
    <Routes>
      <Route path="/auth" element={token ? <Navigate to="/courses" replace /> : <AuthPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/courses" replace />} />
        <Route path="courses" element={<CoursesPage />} />
        <Route path="materials" element={<MaterialsPage />} />
        <Route path="chat" element={<ChatPage />} />
        <Route path="plans" element={<PlansPage />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="profile" element={<ProfilePage />} />
      </Route>
      <Route path="*" element={<Navigate to={token ? "/courses" : "/auth"} replace />} />
    </Routes>
  );
}
