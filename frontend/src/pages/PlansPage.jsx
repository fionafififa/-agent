import { useEffect, useMemo, useState } from "react";
import { Archive, ArrowRight, CalendarDays, Clock3, ListTodo, NotebookTabs, Sparkles, WandSparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { planApi } from "../api/client.js";
import { EmptyState, LoadingLine, Notice } from "../components/Feedback.jsx";
import { shortDate } from "../components/format.js";
import { useCourses } from "../context/CourseContext.jsx";

const blankPlan = { goal: "", deadline: "", daily_hours: 2 };
const priorities = [
  { value: "urgent", label: "最高" }, { value: "high", label: "高" },
  { value: "medium", label: "普通" }, { value: "low", label: "低" },
];

function createCourseConfig(course, index = 0) {
  return { course_id: course.id, course_name: course.name, priority: index === 0 ? "high" : "medium" };
}

export default function PlansPage() {
  const { courses, currentCourse } = useCourses();
  const [mode, setMode] = useState("single");
  const [plans, setPlans] = useState([]);
  const [activePlan, setActivePlan] = useState(null);
  const [form, setForm] = useState(blankPlan);
  const [courseConfigs, setCourseConfigs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function loadPlans(selectFirst = false) {
    if (!currentCourse) return;
    setLoading(true);
    try {
      const data = await planApi.list(currentCourse.id);
      const items = data.items || [];
      setPlans(items);
      if (selectFirst && items[0]) await loadPlanDetail(items[0].id, currentCourse.id);
      if (selectFirst && !items[0]) setActivePlan(null);
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  }

  async function loadPlanDetail(planId, courseId = currentCourse?.id) {
    if (!courseId) return;
    try {
      const detail = await planApi.detail(courseId, planId);
      const course = courses.find((item) => item.id === detail.course_id) || currentCourse;
      setActivePlan({ ...detail, course_name: course?.name });
    } catch (err) { setError(err.message); }
  }

  useEffect(() => {
    setPlans([]); setActivePlan(null); setNotice(""); setError(""); loadPlans(true);
  }, [currentCourse?.id]);

  useEffect(() => {
    if (mode === "multi" && !courseConfigs.length && courses.length) {
      setCourseConfigs(courses.slice(0, 2).map(createCourseConfig));
    }
  }, [mode, courses]);

  function toggleCourse(course) {
    setCourseConfigs((prev) => prev.some((item) => item.course_id === course.id)
      ? prev.filter((item) => item.course_id !== course.id)
      : [...prev, createCourseConfig(course, prev.length)]);
  }

  async function submit(event) {
    event.preventDefault();
    if (!form.goal.trim() || (mode === "single" && !currentCourse)) return;
    const targets = mode === "single"
      ? [{ course_id: currentCourse.id, course_name: currentCourse.name, priority: "high" }]
      : courseConfigs;
    if (!targets.length) return;
    setSaving(true); setNotice(""); setError("");
    try {
      const results = [];
      for (const target of targets) {
        try {
          const plan = await planApi.create(target.course_id, {
            goal: form.goal.trim(), deadline: form.deadline || null,
            daily_hours: Number(form.daily_hours) || 2, course_priority: target.priority,
          });
          results.push({ ok: true, target, plan });
        } catch (err) { results.push({ ok: false, target, error: err.message }); }
      }
      const first = results.find((item) => item.ok);
      if (first) setActivePlan({ ...first.plan, course_name: first.target.course_name });
      const failures = results.filter((item) => !item.ok);
      if (failures.length) setError(failures.map((item) => `${item.target.course_name}：${item.error}`).join("；"));
      if (first) {
        const defaultTip = first.plan.deadline_was_defaulted ? `目标中没有日期，已默认安排 7 天并生成至 ${shortDate(first.plan.deadline)}。` : "";
        setNotice(`AI 已生成 ${results.length - failures.length} 门课程的个性化计划与任务。${defaultTip}`);
        setForm(blankPlan); await loadPlans();
      }
    } finally { setSaving(false); }
  }

  async function archivePlan() {
    if (!activePlan) return;
    try {
      const detail = await planApi.archive(activePlan.course_id, activePlan.id);
      setActivePlan({ ...detail, course_name: activePlan.course_name });
      setNotice("计划已归档"); await loadPlans();
    } catch (err) { setError(err.message); }
  }

  const progress = useMemo(() => activePlan?.total_phases
    ? Math.round(((activePlan.completed_phases || 0) / activePlan.total_phases) * 100) : 0, [activePlan]);

  if (!courses.length) return <EmptyState icon={NotebookTabs} title="请先创建课程">AI 会结合课程资料和目标生成计划。</EmptyState>;

  return (
    <section className="smart-plan-page">
      <div className="plan-hero panel">
        <div className="plan-hero-copy">
          <span className="ai-kicker"><WandSparkles size={15} />AI 学习规划</span>
          <h2>告诉我你想达成什么</h2>
          <p>可以直接说“下周五前复习完网络层并完成两套题”。我会理解日期、课程重点和可用时间，再拆成可执行任务。</p>
        </div>
        {error && <Notice type="error">{error}</Notice>}
        {notice && <Notice type="success">{notice}</Notice>}
        <form className="smart-plan-form" onSubmit={submit}>
          <div className="segmented plan-mode">
            <button type="button" className={mode === "single" ? "active" : ""} onClick={() => setMode("single")}>当前课程</button>
            <button type="button" className={mode === "multi" ? "active" : ""} onClick={() => setMode("multi")}>多门课程</button>
          </div>
          <label className="goal-composer"><textarea rows={3} value={form.goal} onChange={(e) => setForm({ ...form, goal: e.target.value })} placeholder="例如：两周内优先完成计算机网络复习，高数每天巩固 30 分钟，准备期末考试" required /></label>
          {mode === "multi" && <div className="priority-course-grid">
            {courses.map((course) => {
              const config = courseConfigs.find((item) => item.course_id === course.id);
              return <div key={course.id} className={`priority-course ${config ? "selected" : ""}`}>
                <button type="button" onClick={() => toggleCourse(course)}>{course.name}</button>
                {config && <select value={config.priority} onChange={(e) => setCourseConfigs((prev) => prev.map((item) => item.course_id === course.id ? { ...item, priority: e.target.value } : item))} aria-label={`${course.name}优先级`}>
                  {priorities.map((item) => <option key={item.value} value={item.value}>{item.label}优先级</option>)}
                </select>}
              </div>;
            })}
          </div>}
          <div className="plan-options">
            <label><CalendarDays size={16} /><span>截止日期（可选）</span><input type="date" value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} /></label>
            <label><Clock3 size={16} /><span>每天可用</span><input type="number" min="0.5" step="0.5" value={form.daily_hours} onChange={(e) => setForm({ ...form, daily_hours: e.target.value })} /><em>小时</em></label>
            <p>{form.deadline ? "会优先采用你选择的日期" : "不填也可以：AI 会读目标里的日期，否则默认 7 天"}</p>
          </div>
          <button className="primary-button generate-button" disabled={saving || (mode === "multi" && !courseConfigs.length)}><Sparkles size={17} />{saving ? "AI 正在理解目标并安排任务…" : "生成专属计划"}</button>
        </form>
      </div>

      <div className="plan-overview-grid">
        <div className="panel plan-focus">
          <div className="section-heading"><div><span className="eyebrow">Overview</span><h2>计划概览</h2></div>{activePlan && <span className="plan-progress-pill">{progress}%</span>}</div>
          {loading && <LoadingLine />}
          {!activePlan && !loading && <EmptyState icon={NotebookTabs} title="还没有计划">写下一句话，让 AI 帮你安排接下来几天。</EmptyState>}
          {activePlan && <>
            <div className="active-plan-head"><div><span>{activePlan.course_name}</span><h3>{activePlan.goal}</h3><p>{shortDate(activePlan.deadline)} 前完成 · 每天 {activePlan.daily_hours} 小时</p></div><button className="ghost-button" onClick={archivePlan}><Archive size={15} />归档</button></div>
            <div className="phase-roadmap">
              {activePlan.phases?.map((phase, index) => <article key={phase.id} className={phase.is_completed ? "completed" : ""}>
                <span className="phase-index">{index + 1}</span><div><strong>{phase.title}</strong><p>{phase.description}</p><small>{shortDate(phase.start_date)} — {shortDate(phase.end_date)} · {phase.estimated_hours} 小时</small></div>
              </article>)}
            </div>
            <Link className="task-handoff" to="/tasks"><span><ListTodo size={18} /><b>{activePlan.tasks?.length || 0} 个具体任务已放入任务页</b></span><span>开始执行 <ArrowRight size={16} /></span></Link>
          </>}
        </div>
        <aside className="panel plan-library">
          <div className="section-heading compact"><div><span className="eyebrow">Library</span><h2>最近计划</h2></div><NotebookTabs size={18} /></div>
          <div className="plan-history-list">{plans.map((plan) => <button key={plan.id} className={`plan-history-item ${activePlan?.id === plan.id ? "active" : ""}`} onClick={() => loadPlanDetail(plan.id, currentCourse.id)}><strong>{plan.goal}</strong><span>{shortDate(plan.deadline)} · {plan.total_phases || 0} 个阶段</span></button>)}</div>
        </aside>
      </div>
    </section>
  );
}
