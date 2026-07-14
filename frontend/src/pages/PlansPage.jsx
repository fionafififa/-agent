import { useEffect, useMemo, useState } from "react";
import { Archive, ArrowRight, CheckCircle2, Circle, ListTodo, NotebookTabs, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { planApi, taskApi } from "../api/client.js";
import { EmptyState, LoadingLine, Notice } from "../components/Feedback.jsx";
import { shortDate } from "../components/format.js";
import { useCourses } from "../context/CourseContext.jsx";

const blankPlan = { goal: "", deadline: "", daily_hours: 2 };

function createCourseConfig(course) {
  return { course_id: course.id, course_name: course.name, deadline: "", daily_hours: "" };
}

export default function PlansPage() {
  const { courses, currentCourse } = useCourses();
  const [mode, setMode] = useState("single");
  const [plans, setPlans] = useState([]);
  const [activePlan, setActivePlan] = useState(null);
  const [multiResults, setMultiResults] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [form, setForm] = useState(blankPlan);
  const [courseConfigs, setCourseConfigs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function loadPlans(selectFirst = false) {
    if (!currentCourse) return;
    setLoading(true);
    setError("");
    try {
      const data = await planApi.list(currentCourse.id);
      const items = data.items || [];
      setPlans(items);
      if (selectFirst && items[0]) await loadPlanDetail(items[0].id, currentCourse.id);
      if (selectFirst && !items[0]) setActivePlan(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadPlanDetail(planId, courseId = currentCourse?.id) {
    if (!courseId || !planId) return;
    try {
      const detail = await planApi.detail(courseId, planId);
      const course = courses.find((item) => item.id === detail.course_id) || currentCourse;
      setActivePlan({ ...detail, course_name: course?.name });
    } catch (err) {
      setError(err.message);
    }
  }

  async function loadTasks() {
    if (!currentCourse) {
      setTasks([]);
      return;
    }
    try {
      const data = await taskApi.list(currentCourse.id, { status: "todo", pageSize: 4 });
      setTasks((data.items || []).map((task) => ({ ...task, course_id: currentCourse.id, course_name: currentCourse.name })));
    } catch {
      setTasks([]);
    }
  }

  useEffect(() => {
    setPlans([]);
    setActivePlan(null);
    setMultiResults([]);
    setNotice("");
    setError("");
    loadPlans(true);
    loadTasks();
  }, [currentCourse?.id]);

  useEffect(() => {
    if (mode === "multi" && courseConfigs.length === 0 && courses.length > 0) {
      setCourseConfigs(courses.slice(0, 2).map(createCourseConfig));
    }
  }, [mode, courses]);

  function toggleCourse(course) {
    setCourseConfigs((prev) => {
      if (prev.some((item) => item.course_id === course.id)) return prev.filter((item) => item.course_id !== course.id);
      return [...prev, createCourseConfig(course)];
    });
  }

  function updateCourseConfig(courseId, key, value) {
    setCourseConfigs((prev) => prev.map((item) => item.course_id === courseId ? { ...item, [key]: value } : item));
  }

  async function submit(event) {
    event.preventDefault();
    if (!form.goal.trim()) return;
    if (mode === "single" && !currentCourse) return;
    if (mode === "multi" && courseConfigs.length === 0) return;

    setSaving(true);
    setNotice("");
    setError("");
    setMultiResults([]);

    try {
      if (mode === "single") {
        const detail = await planApi.create(currentCourse.id, {
          goal: form.goal.trim(),
          deadline: form.deadline,
          daily_hours: Number(form.daily_hours) || 1,
        });
        setForm(blankPlan);
        setActivePlan({ ...detail, course_name: currentCourse.name });
        setNotice("学习计划已生成");
        await loadPlans();
        await loadTasks();
        return;
      }

      const results = [];
      for (const config of courseConfigs) {
        try {
          const detail = await planApi.create(config.course_id, {
            goal: form.goal.trim(),
            deadline: config.deadline || form.deadline,
            daily_hours: Number(config.daily_hours || form.daily_hours) || 1,
          });
          results.push({ ok: true, course_id: config.course_id, course_name: config.course_name, plan: { ...detail, course_name: config.course_name } });
        } catch (err) {
          results.push({ ok: false, course_id: config.course_id, course_name: config.course_name, error: err.message });
        }
      }
      setMultiResults(results);
      const firstSuccess = results.find((item) => item.ok);
      if (firstSuccess) setActivePlan(firstSuccess.plan);
      const successCount = results.filter((item) => item.ok).length;
      const failedCount = results.length - successCount;
      setNotice(failedCount ? `已生成 ${successCount} 门课程计划，${failedCount} 门失败` : `已生成 ${successCount} 门课程计划`);
      setForm(blankPlan);
      await loadPlans();
      await loadTasks();
    } catch (err) {
      setNotice(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function togglePhase(phase) {
    if (!activePlan) return;
    const courseId = activePlan.course_id || currentCourse?.id;
    if (!courseId) return;
    try {
      await planApi.updatePhase(courseId, activePlan.id, phase.id, { is_completed: !phase.is_completed });
      await loadPlanDetail(activePlan.id, courseId);
      await loadPlans();
    } catch (err) {
      setError(err.message);
    }
  }

  async function archivePlan() {
    if (!activePlan) return;
    const courseId = activePlan.course_id || currentCourse?.id;
    if (!courseId) return;
    try {
      const detail = await planApi.archive(courseId, activePlan.id);
      setActivePlan({ ...detail, course_name: activePlan.course_name });
      await loadPlans();
      setNotice("计划已归档");
    } catch (err) {
      setError(err.message);
    }
  }

  const progress = useMemo(() => {
    if (!activePlan?.total_phases) return 0;
    return Math.round(((activePlan.completed_phases || 0) / activePlan.total_phases) * 100);
  }, [activePlan]);

  if (courses.length === 0) return <EmptyState icon={NotebookTabs} title="请先创建课程">计划会基于课程、截止时间和每日可用时间生成。</EmptyState>;

  return (
    <section className="page-grid plans-page">
      <div className="panel wide-panel">
        <div className="section-heading"><div><span className="eyebrow">Plans</span><h2>学习计划</h2></div><Sparkles size={20} /></div>
        {error && <Notice type="error">{error}</Notice>}
        {notice && <Notice type={notice.includes("已") ? "success" : "error"}>{notice}</Notice>}
        <form className="plan-form" onSubmit={submit}>
          <div className="segmented plan-mode">
            <button type="button" className={mode === "single" ? "active" : ""} onClick={() => setMode("single")}>当前课程</button>
            <button type="button" className={mode === "multi" ? "active" : ""} onClick={() => setMode("multi")}>多门课程</button>
          </div>
          <label>学习目标<textarea rows={4} value={form.goal} onChange={(e) => setForm({ ...form, goal: e.target.value })} placeholder={mode === "multi" ? "例如：两周内完成高数、英语和计组期末复习" : "例如：两周内完成第 3-5 章复习并准备期中考试"} required /></label>
          <div className="form-row">
            <label>{mode === "multi" ? "默认截止日期" : "截止日期"}<input type="date" value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} required /></label>
            <label>默认每日可用时间<input type="number" min="0.5" step="0.5" value={form.daily_hours} onChange={(e) => setForm({ ...form, daily_hours: e.target.value })} /></label>
          </div>
          {mode === "multi" && (
            <div className="multi-course-box">
              <div className="course-chip-list">
                {courses.map((course) => (
                  <button key={course.id} type="button" className={`course-chip ${courseConfigs.some((item) => item.course_id === course.id) ? "active" : ""}`} onClick={() => toggleCourse(course)}>
                    {course.name}
                  </button>
                ))}
              </div>
              <div className="course-config-list">
                {courseConfigs.map((config) => (
                  <div key={config.course_id} className="course-config-row">
                    <strong>{config.course_name}</strong>
                    <label>截止日期<input type="date" value={config.deadline} onChange={(e) => updateCourseConfig(config.course_id, "deadline", e.target.value)} /></label>
                    <label>每日小时<input type="number" min="0.5" step="0.5" value={config.daily_hours} placeholder={String(form.daily_hours)} onChange={(e) => updateCourseConfig(config.course_id, "daily_hours", e.target.value)} /></label>
                    <span className="config-note">为空则使用默认值</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <button className="primary-button" disabled={saving || (mode === "multi" && courseConfigs.length === 0)}><NotebookTabs size={17} />{saving ? "生成中..." : "生成学习计划"}</button>
        </form>

        {multiResults.length > 0 && (
          <div className="multi-result-list">
            <div className="section-heading compact"><div><span className="eyebrow">Multi-course</span><h2>本次多课程生成结果</h2></div></div>
            {multiResults.map((result) => (
              <article key={result.course_id} className={`multi-result-card ${result.ok ? "" : "failed"}`}>
                <div>
                  <strong>{result.course_name}</strong>
                  <span>{result.ok ? `${shortDate(result.plan.deadline)} 前完成 · ${result.plan.total_phases || 0} 阶段` : result.error}</span>
                </div>
                {result.ok && <button className="ghost-button" type="button" onClick={() => setActivePlan(result.plan)}>查看</button>}
              </article>
            ))}
          </div>
        )}

        {loading && <LoadingLine />}
        {!activePlan && !loading && <EmptyState icon={NotebookTabs} title="还没有计划">输入目标和截止日期，生成一个可追踪的学习计划。</EmptyState>}
        {activePlan && (
          <div className="plan-detail-stack">
            <div className="plan-summary-card">
              <div><span className="eyebrow">{activePlan.course_name || currentCourse?.name}</span><h3>{activePlan.goal}</h3><p>{shortDate(activePlan.deadline)} 前完成 · 每日 {activePlan.daily_hours} 小时</p></div>
              <div className="progress-ring"><strong>{progress}%</strong><span>{activePlan.completed_phases || 0}/{activePlan.total_phases || 0}</span></div>
            </div>
            <div className="plan-card-list">
              {activePlan.phases?.map((phase) => (
                <article key={phase.id} className={`plan-card ${phase.is_completed ? "completed" : ""}`}>
                  <button className="icon-button" onClick={() => togglePhase(phase)} title={phase.is_completed ? "标记未完成" : "标记完成"}>{phase.is_completed ? <CheckCircle2 size={18} /> : <Circle size={18} />}</button>
                  <div>
                    <div className="phase-title-line"><strong>{phase.title}</strong><span>{activePlan.course_name || currentCourse?.name}</span></div>
                    <span>{shortDate(phase.start_date)} - {shortDate(phase.end_date)} · {phase.estimated_hours} 小时</span>
                    <p>{phase.description}</p>
                  </div>
                </article>
              ))}
            </div>
            <button type="button" className="secondary-button" onClick={archivePlan}><Archive size={16} />归档当前计划</button>
          </div>
        )}
      </div>
      <aside className="panel side-panel">
        <div className="section-heading compact"><div><span className="eyebrow">History</span><h2>{currentCourse?.name || "当前课程"}计划</h2></div><NotebookTabs size={18} /></div>
        <div className="plan-history-list">
          {plans.map((plan) => (
            <button key={plan.id} className={`plan-history-item ${activePlan?.id === plan.id ? "active" : ""}`} onClick={() => loadPlanDetail(plan.id, currentCourse.id)}>
              <strong>{plan.goal}</strong>
              <span>{shortDate(plan.deadline)} · {plan.completed_phases || 0}/{plan.total_phases || 0} 阶段 · {plan.status}</span>
            </button>
          ))}
        </div>
        {plans.length === 0 && <EmptyState icon={NotebookTabs} title="暂无历史计划">当前课程生成后会保存在这里。</EmptyState>}
        <div className="section-heading compact task-preview-heading"><div><span className="eyebrow">Tasks</span><h2>待办预览</h2></div><ListTodo size={18} /></div>
        {tasks.map((task) => (
          <div className="task-card" key={task.id}><span className={`priority ${task.priority}`}></span><div><strong>{task.title}</strong><span>{task.course_name} · {shortDate(task.due_date)} · {task.estimated_minutes || 0} 分钟</span></div></div>
        ))}
        {tasks.length === 0 && <EmptyState icon={ListTodo} title="暂无待办">计划生成后会自动生成阶段任务。</EmptyState>}
        <Link className="secondary-button full-width" to="/tasks"><ArrowRight size={16} />打开任务页</Link>
      </aside>
    </section>
  );
}
