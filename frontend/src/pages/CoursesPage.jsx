import { useEffect, useState } from "react";
import { Archive, BookOpen, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { courseApi } from "../api/client.js";
import { EmptyState, LoadingLine, Notice } from "../components/Feedback.jsx";
import { shortDate } from "../components/format.js";
import { useCourses } from "../context/CourseContext.jsx";

const blankCourse = { name: "", description: "", teacher: "", semester: "" };

export default function CoursesPage() {
  const { courses, currentCourse, setCurrentCourse, refreshCourses, loading, error } = useCourses();
  const [search, setSearch] = useState("");
  const [form, setForm] = useState(blankCourse);
  const [editingId, setEditingId] = useState(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => { refreshCourses(); }, []);

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setNotice("");
    try {
      if (editingId) await courseApi.update(editingId, form);
      else await courseApi.create(form);
      setForm(blankCourse);
      setEditingId(null);
      await refreshCourses(search);
      setNotice(editingId ? "课程已更新" : "课程已创建");
    } catch (err) {
      setNotice(err.message);
    } finally {
      setSaving(false);
    }
  }

  function editCourse(course) {
    setEditingId(course.id);
    setForm({ name: course.name || "", description: course.description || "", teacher: course.teacher || "", semester: course.semester || "" });
  }

  async function removeCourse(course) {
    if (!confirm(`删除课程「${course.name}」？相关资料和对话也会删除。`)) return;
    await courseApi.remove(course.id);
    await refreshCourses(search);
  }

  return (
    <section className="page-grid courses-page">
      <div className="panel wide-panel">
        <div className="section-heading">
          <div><span className="eyebrow">Courses</span><h2>课程卡片</h2></div>
          <form className="search-box" onSubmit={(e) => { e.preventDefault(); refreshCourses(search); }}>
            <Search size={16} /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="搜索课程" />
          </form>
        </div>
        {error && <Notice type="error">{error}</Notice>}
        {loading && <LoadingLine />}
        {!loading && courses.length === 0 && <EmptyState icon={BookOpen} title="还没有课程">先创建一门课，再上传资料并开始提问。</EmptyState>}
        <div className="card-grid">
          {courses.map((course) => (
            <article key={course.id} className={`course-card ${currentCourse?.id === course.id ? "selected" : ""}`} onClick={() => setCurrentCourse(course.id)}>
              <div className="card-topline"><span>{course.semester || "未设置学期"}</span><span className={`status-dot ${course.status}`}>{course.status === "archived" ? "已归档" : "进行中"}</span></div>
              <h3>{course.name}</h3>
              <p>{course.description || "这门课还没有简介。"}</p>
              <div className="meta-row"><span>{course.teacher || "未设置教师"}</span><span>{course.material_count || 0} 份资料</span><span>{shortDate(course.created_at)}</span></div>
              <div className="card-actions">
                <button className="ghost-button" onClick={(e) => { e.stopPropagation(); editCourse(course); }}><Pencil size={15} />编辑</button>
                <button className="ghost-button danger" onClick={(e) => { e.stopPropagation(); removeCourse(course); }}><Trash2 size={15} />删除</button>
              </div>
            </article>
          ))}
        </div>
      </div>
      <aside className="panel side-panel">
        <div className="section-heading compact"><div><span className="eyebrow">Compose</span><h2>{editingId ? "编辑课程" : "新建课程"}</h2></div><Plus size={18} /></div>
        <form className="stack-form" onSubmit={submit}>
          <label>课程名称<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></label>
          <label>授课教师<input value={form.teacher} onChange={(e) => setForm({ ...form, teacher: e.target.value })} /></label>
          <label>学期<input value={form.semester} onChange={(e) => setForm({ ...form, semester: e.target.value })} placeholder="2026 春" /></label>
          <label>简介<textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={5} /></label>
          {notice && <Notice type={notice.includes("已") ? "success" : "error"}>{notice}</Notice>}
          <button className="primary-button" disabled={saving}>{saving ? "保存中..." : editingId ? "保存课程" : "创建课程"}</button>
          {editingId && <button type="button" className="secondary-button" onClick={() => { setEditingId(null); setForm(blankCourse); }}><Archive size={16} />取消编辑</button>}
        </form>
      </aside>
    </section>
  );
}
