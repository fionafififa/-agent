import { useEffect, useMemo, useState } from "react";
import { Archive, CalendarClock, CheckCircle2, Circle, Clock3, ListTodo, Pencil, Plus, Search, Sparkles, Trash2 } from "lucide-react";
import { taskApi } from "../api/client.js";
import { EmptyState, LoadingLine, Notice } from "../components/Feedback.jsx";
import { shortDate } from "../components/format.js";
import { useCourses } from "../context/CourseContext.jsx";

const blankTask = {
  course_id: "",
  title: "",
  description: "",
  priority: "medium",
  due_date: "",
  estimated_minutes: 0,
  status: "todo",
};

const statusLabels = {
  todo: "待办",
  in_progress: "进行中",
  done: "已完成",
};

const priorityLabels = {
  low: "低",
  medium: "中",
  high: "高",
  urgent: "紧急",
};

export default function TasksPage() {
  const { courses, currentCourse } = useCourses();
  const [tasks, setTasks] = useState([]);
  const [filters, setFilters] = useState({ courseId: "", status: "", priority: "" });
  const [form, setForm] = useState({ ...blankTask, course_id: currentCourse?.id || "" });
  const [editingId, setEditingId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function loadCourseTasks(course, nextFilters) {
    const data = await taskApi.list(course.id, {
      status: nextFilters.status,
      priority: nextFilters.priority,
      pageSize: 50,
    });
    return (data.items || []).map((task) => ({ ...task, course_id: course.id, course_name: course.name }));
  }

  async function loadTasks(nextFilters = filters) {
    setLoading(true);
    setError("");
    try {
      if (nextFilters.courseId) {
        const course = courses.find((item) => String(item.id) === String(nextFilters.courseId));
        setTasks(course ? await loadCourseTasks(course, nextFilters) : []);
      } else {
        const results = await Promise.all(courses.map((course) => loadCourseTasks(course, nextFilters).catch(() => [])));
        setTasks(results.flat().sort((a, b) => String(a.due_date || "9999-12-31").localeCompare(String(b.due_date || "9999-12-31"))));
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setTasks([]);
    setEditingId(null);
    setForm({ ...blankTask, course_id: currentCourse?.id || "" });
    setNotice("");
    loadTasks();
  }, [currentCourse?.id, courses.length]);

  async function submit(event) {
    event.preventDefault();
    const targetCourseId = form.course_id || currentCourse?.id;
    if (!targetCourseId || !form.title.trim()) return;
    setSaving(true);
    setNotice("");
    try {
      const payload = {
        title: form.title.trim(),
        description: form.description.trim() || null,
        priority: form.priority,
        due_date: form.due_date || null,
        estimated_minutes: Number(form.estimated_minutes) || 0,
        status: form.status,
      };
      if (editingId) await taskApi.update(targetCourseId, editingId, payload);
      else await taskApi.create(targetCourseId, payload);
      setForm({ ...blankTask, course_id: targetCourseId });
      setEditingId(null);
      setNotice(editingId ? "任务已更新" : "任务已创建");
      await loadTasks();
    } catch (err) {
      setNotice(err.message);
    } finally {
      setSaving(false);
    }
  }

  function editTask(task) {
    setEditingId(task.id);
    setForm({
      course_id: task.course_id || currentCourse?.id || "",
      title: task.title || "",
      description: task.description || "",
      priority: task.priority || "medium",
      due_date: task.due_date || "",
      estimated_minutes: task.estimated_minutes || 0,
      status: task.status || "todo",
    });
  }

  async function updateStatus(task, status) {
    if (task.status === status) return;
    const targetCourseId = task.course_id || currentCourse?.id;
    if (!targetCourseId) return;
    try {
      await taskApi.update(targetCourseId, task.id, { status });
      await loadTasks();
    } catch (err) {
      setError(err.message);
    }
  }

  async function removeTask(task) {
    if (!confirm(`删除任务「${task.title}」？`)) return;
    const targetCourseId = task.course_id || currentCourse?.id;
    if (!targetCourseId) return;
    try {
      await taskApi.remove(targetCourseId, task.id);
      if (editingId === task.id) {
        setEditingId(null);
        setForm({ ...blankTask, course_id: currentCourse?.id || "" });
      }
      await loadTasks();
    } catch (err) {
      setError(err.message);
    }
  }

  function applyFilter(key, value) {
    const next = { ...filters, [key]: value };
    setFilters(next);
    loadTasks(next);
  }

  function courseName(task) {
    return task.course_name || courses.find((course) => course.id === task.course_id)?.name || currentCourse?.name || "未标注课程";
  }

  const stats = useMemo(() => ({
    total: tasks.length,
    pending: tasks.filter((task) => task.status !== "done").length,
    done: tasks.filter((task) => task.status === "done").length,
  }), [tasks]);

  if (courses.length === 0) return <EmptyState icon={ListTodo} title="请先创建课程">待办任务需要绑定到课程。</EmptyState>;

  return (
    <section className="page-grid tasks-page">
      <div className="panel wide-panel">
        <div className="section-heading">
          <div><span className="eyebrow">Tasks</span><h2>我的学习任务</h2><p className="heading-note">计划在这里落地，一次只关注下一件事。</p></div>
          <div className="task-filters">
            <Search size={16} />
            <select value={filters.courseId} onChange={(e) => applyFilter("courseId", e.target.value)} aria-label="按课程筛选">
              <option value="">全部课程</option>
              {courses.map((course) => <option key={course.id} value={course.id}>{course.name}</option>)}
            </select>
            <select value={filters.status} onChange={(e) => applyFilter("status", e.target.value)} aria-label="按状态筛选">
              <option value="">全部状态</option>
              <option value="todo">待办</option>
              <option value="in_progress">进行中</option>
              <option value="done">已完成</option>
            </select>
            <select value={filters.priority} onChange={(e) => applyFilter("priority", e.target.value)} aria-label="按优先级筛选">
              <option value="">全部优先级</option>
              <option value="urgent">紧急</option>
              <option value="high">高</option>
              <option value="medium">中</option>
              <option value="low">低</option>
            </select>
          </div>
        </div>
        {error && <Notice type="error">{error}</Notice>}
        {loading && <LoadingLine />}
        {!loading && tasks.length === 0 && <EmptyState icon={ListTodo} title="还没有任务">创建一个待办，或从计划页生成阶段任务。</EmptyState>}
        <div className="task-toolbar">
          <span><strong>{stats.pending}</strong> 未完成</span>
          <span><strong>{stats.done}</strong> 已完成</span>
          <span><strong>{stats.total}</strong> 总计</span>
        </div>
        <div className="task-list-grid">
          {tasks.map((task) => (
            <article key={`${task.course_id}-${task.id}`} className={`task-row ${task.status === "done" ? "completed" : ""}`}>
              <button className="icon-button" onClick={() => updateStatus(task, task.status === "done" ? "todo" : "done")} title={task.status === "done" ? "标记为待办" : "标记完成"}>
                {task.status === "done" ? <CheckCircle2 size={18} /> : <Circle size={18} />}
              </button>
              <div className="task-main">
                <div className="task-title-line">
                  <h3>{task.title}</h3>
                  <span className="course-badge">{courseName(task)}</span>
                  {task.plan_id && <span className="ai-task-badge"><Sparkles size={11} />计划任务</span>}
                  <span className={`priority-badge ${task.priority}`}>{priorityLabels[task.priority] || task.priority}</span>
                  <span className={`status-badge ${task.status}`}>{statusLabels[task.status] || task.status}</span>
                </div>
                {task.description && <p>{task.description}</p>}
                <div className="meta-row">
                  <span><CalendarClock size={13} />{shortDate(task.due_date)}</span>
                  <span><Clock3 size={13} />{task.estimated_minutes || 0} 分钟</span>
                </div>
              </div>
              <div className="task-actions">
                {task.status === "todo" && <button className="ghost-button" onClick={() => updateStatus(task, "in_progress")}>开始</button>}
                {task.status === "in_progress" && <button className="ghost-button" onClick={() => updateStatus(task, "todo")}>搁置</button>}
                <button className="icon-button" onClick={() => editTask(task)} title="编辑"><Pencil size={16} /></button>
                <button className="icon-button danger" onClick={() => removeTask(task)} title="删除"><Trash2 size={16} /></button>
              </div>
            </article>
          ))}
        </div>
      </div>
      <aside className="panel side-panel">
        <div className="section-heading compact"><div><span className="eyebrow">Compose</span><h2>{editingId ? "编辑任务" : "新建任务"}</h2></div><Plus size={18} /></div>
        <form className="stack-form" onSubmit={submit}>
          <label>所属课程
            <select value={form.course_id} onChange={(e) => setForm({ ...form, course_id: e.target.value })} required>
              <option value="">选择课程</option>
              {courses.map((course) => <option key={course.id} value={course.id}>{course.name}</option>)}
            </select>
          </label>
          <label>任务标题<input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required /></label>
          <label>描述<textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={4} /></label>
          <div className="form-row">
            <label>优先级<select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
              <option value="low">低</option>
              <option value="medium">中</option>
              <option value="high">高</option>
              <option value="urgent">紧急</option>
            </select></label>
            <label>状态<select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              <option value="todo">待办</option>
              <option value="in_progress">进行中</option>
              <option value="done">已完成</option>
            </select></label>
          </div>
          <div className="form-row">
            <label>截止日期<input type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} /></label>
            <label>预计分钟<input type="number" min="0" value={form.estimated_minutes} onChange={(e) => setForm({ ...form, estimated_minutes: e.target.value })} /></label>
          </div>
          {notice && <Notice type={notice.includes("已") ? "success" : "error"}>{notice}</Notice>}
          <button className="primary-button" disabled={saving}>{saving ? "保存中..." : editingId ? "保存任务" : "创建任务"}</button>
          {editingId && <button type="button" className="secondary-button" onClick={() => { setEditingId(null); setForm({ ...blankTask, course_id: currentCourse?.id || "" }); }}><Archive size={16} />取消编辑</button>}
        </form>
      </aside>
    </section>
  );
}
