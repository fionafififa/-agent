import { useEffect, useMemo, useState } from "react";
import { Eye, FileText, FolderOpen, Layers3, Search, Trash2, Upload } from "lucide-react";
import { materialApi } from "../api/client.js";
import { EmptyState, LoadingLine, Notice } from "../components/Feedback.jsx";
import { formatBytes, shortDate } from "../components/format.js";
import { useCourses } from "../context/CourseContext.jsx";
import MaterialPreview from "../components/MaterialPreview.jsx";

const materialTypes = [
  { value: "", label: "全部类型" },
  { value: "pdf", label: "PDF" },
  { value: "docx", label: "DOCX" },
  { value: "pptx", label: "PPTX" },
  { value: "txt", label: "TXT" },
  { value: "md", label: "MD" },
];

function normalizeSearchItem(item) {
  return {
    id: item.material_id,
    title: item.material_title,
    course_id: item.course_id,
    course_name: item.course_name,
    file_format: item.material_type,
    material_type: item.material_type,
    matched_chunk: item.matched_chunk,
    isSearchResult: true,
  };
}

export default function MaterialsPage() {
  const { courses, currentCourse } = useCourses();
  const [materials, setMaterials] = useState([]);
  const [detail, setDetail] = useState(null);
  const [file, setFile] = useState(null);
  const [filters, setFilters] = useState({ scope: "current", keyword: "", fileType: "" });
  const [loading, setLoading] = useState(false);
  const [working, setWorking] = useState(false);
  const [notice, setNotice] = useState("");

  const isSearching = filters.scope === "all" || Boolean(filters.keyword.trim()) || Boolean(filters.fileType);

  async function loadMaterials(nextFilters = filters) {
    if (!currentCourse && nextFilters.scope !== "all") return;
    setLoading(true);
    setNotice("");
    try {
      if (nextFilters.scope === "all" || nextFilters.keyword.trim() || nextFilters.fileType) {
        if (!nextFilters.keyword.trim()) {
          setMaterials([]);
          setNotice("跨课程或类型检索需要输入关键词");
          return;
        }
        const data = await materialApi.search({
          keyword: nextFilters.keyword.trim(),
          courseId: nextFilters.scope === "current" ? currentCourse?.id : "",
          fileType: nextFilters.fileType,
          pageSize: 50,
        });
        setMaterials((data.items || []).map(normalizeSearchItem));
      } else {
        const data = await materialApi.list(currentCourse.id, { pageSize: 50 });
        setMaterials(data.items || []);
      }
    } catch (err) {
      setNotice(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setDetail(null);
    loadMaterials();
  }, [currentCourse?.id]);

  async function upload(event) {
    event.preventDefault();
    if (!file || !currentCourse) return;
    setWorking(true);
    setNotice("");
    try {
      const uploaded = await materialApi.upload(currentCourse.id, file);
      setFile(null);
      event.target.reset();
      await loadMaterials({ scope: "current", keyword: "", fileType: "" });
      setFilters({ scope: "current", keyword: "", fileType: "" });
      if (uploaded?.id) setDetail(await materialApi.detail(uploaded.id));
      setNotice("资料已上传");
    } catch (err) {
      setNotice(err.message);
    } finally {
      setWorking(false);
    }
  }

  async function openDetail(material) {
    setWorking(true);
    setNotice("");
    try {
      setDetail(await materialApi.detail(material.id));
    } catch (err) {
      setNotice(err.message);
    } finally {
      setWorking(false);
    }
  }

  async function remove(material, event) {
    event?.stopPropagation();
    if (!confirm(`删除资料「${material.title}」？`)) return;
    await materialApi.remove(material.id);
    if (detail?.id === material.id) setDetail(null);
    await loadMaterials();
  }

  function updateFilter(key, value) {
    setFilters((prev) => ({ ...prev, [key]: value }));
  }

  async function search(event) {
    event.preventDefault();
    await loadMaterials();
  }

  function resetSearch() {
    const next = { scope: "current", keyword: "", fileType: "" };
    setFilters(next);
    loadMaterials(next);
  }

  const title = useMemo(() => {
    if (filters.scope === "all") return "全部课程资料检索";
    return `${currentCourse?.name || "当前课程"} 的资料`;
  }, [filters.scope, currentCourse]);

  if (!currentCourse && filters.scope !== "all") {
    return <EmptyState icon={FolderOpen} title="请选择课程">资料会按照课程归档。</EmptyState>;
  }

  return (
    <section className="page-grid materials-page">
      <div className="panel wide-panel">
        <div className="section-heading"><div><span className="eyebrow">Materials</span><h2>{title}</h2></div></div>
        {notice && <Notice type={notice.includes("已") ? "success" : "error"}>{notice}</Notice>}
        <form className="upload-strip" onSubmit={upload}>
          <label className="file-input"><Upload size={18} /><span>{file?.name || "选择 PDF / DOCX / PPTX / TXT / MD"}</span><input type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} /></label>
          <button className="primary-button" disabled={!file || working || !currentCourse}>{working ? "处理中..." : "上传并查看"}</button>
        </form>
        <form className="material-search" onSubmit={search}>
          <label>检索范围
            <select value={filters.scope} onChange={(e) => updateFilter("scope", e.target.value)}>
              <option value="current">当前课程</option>
              <option value="all">全部课程</option>
            </select>
          </label>
          <label>关键词
            <input value={filters.keyword} onChange={(e) => updateFilter("keyword", e.target.value)} placeholder="搜索标题或资料内容" />
          </label>
          <label>资料类型
            <select value={filters.fileType} onChange={(e) => updateFilter("fileType", e.target.value)}>
              {materialTypes.map((type) => <option key={type.value} value={type.value}>{type.label}</option>)}
            </select>
          </label>
          <button className="secondary-button"><Search size={16} />检索</button>
          <button type="button" className="secondary-button" onClick={resetSearch}>重置</button>
        </form>
        {loading && <LoadingLine />}
        {!loading && materials.length === 0 && <EmptyState icon={FileText} title={isSearching ? "没有找到资料" : "这门课还没有资料"}>{isSearching ? "调整关键词、课程范围或资料类型后再试。" : "上传课程讲义、阅读材料或复习提纲。"}</EmptyState>}
        <div className="material-list">
          {materials.map((material) => (
            <article key={`${material.isSearchResult ? "search" : "material"}-${material.id}`} className={`material-card ${detail?.id === material.id ? "selected" : ""}`} onClick={() => openDetail(material)}>
              <div className="material-icon"><FileText size={20} /></div>
              <div className="material-body">
                <h3>{material.title}</h3>
                <div className="meta-row">
                  <span>{material.course_name || courses.find((course) => course.id === material.course_id)?.name || currentCourse?.name}</span>
                  <span>{(material.file_format || material.material_type || "FILE").toUpperCase()}</span>
                  {material.file_size ? <span>{formatBytes(material.file_size)}</span> : null}
                  {material.chunk_count !== undefined ? <span>{material.chunk_count || 0} 个片段</span> : null}
                  {material.created_at ? <span>{shortDate(material.created_at)}</span> : null}
                </div>
                {material.matched_chunk?.chunk_text && <p className="matched-text">{material.matched_chunk.chunk_text}</p>}
              </div>
              <button className="icon-button" title="查看" onClick={(event) => { event.stopPropagation(); openDetail(material); }}><Eye size={17} /></button>
              <button className="icon-button danger" title="删除" onClick={(event) => remove(material, event)}><Trash2 size={17} /></button>
            </article>
          ))}
        </div>
      </div>
      <MaterialPreview target={detail} />
    </section>
  );
}
