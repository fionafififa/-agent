import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { courseApi } from "../api/client.js";
import { useAuth } from "./AuthContext.jsx";
// 1. 创建 Context
const CourseContext = createContext(null);
// 2. 创建 Provider 组件管理状态
export function CourseProvider({ children }) {
  const { token } = useAuth();
  const [courses, setCourses] = useState([]);
  const [currentCourseId, setCurrentCourseId] = useState(() => localStorage.getItem("current_course_id") || "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
// ... 状态和方法
  async function refreshCourses(search = "") {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const data = await courseApi.list({ search });
      const items = data.items || [];
      setCourses(items);
      if (!currentCourseId && items[0]) setCurrentCourse(items[0].id);
      if (currentCourseId && !items.some((item) => String(item.id) === String(currentCourseId))) {
        setCurrentCourse(items[0]?.id || "");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function setCurrentCourse(id) {
    const value = id ? String(id) : "";
    setCurrentCourseId(value);
    if (value) localStorage.setItem("current_course_id", value);
    else localStorage.removeItem("current_course_id");
  }

  useEffect(() => {
    if (token) refreshCourses();
    else setCourses([]);
  }, [token]);

  const currentCourse = courses.find((course) => String(course.id) === String(currentCourseId)) || courses[0] || null;
 // 3. 通过 useMemo 缓存 value，避免不必要重渲染
  const value = useMemo(() => ({ courses, currentCourse, currentCourseId, setCurrentCourse, refreshCourses, loading, error }), [courses, currentCourse, currentCourseId, loading, error]);
  return <CourseContext.Provider value={value}>{children}</CourseContext.Provider>;
}
// 4. 创建自定义 Hook 方便使用
export function useCourses() {
  return useContext(CourseContext);
}
