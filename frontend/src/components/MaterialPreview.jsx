import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Download, FileText, Minus, Plus, X } from "lucide-react";
import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { materialApi } from "../api/client.js";
import { EmptyState, LoadingLine, Notice } from "./Feedback.jsx";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

export default function MaterialPreview({ target, onClose, className = "" }) {
  const canvasRef = useRef(null);
  const renderRef = useRef(null);
  const [pdf, setPdf] = useState(null);
  const [detail, setDetail] = useState(null);
  const [page, setPage] = useState(1);
  const [scale, setScale] = useState(1.1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const materialId = target?.material_id || target?.id;
  const excerpt = target?.text || target?.highlight || target?.matched_chunk?.chunk_text || "";

  useEffect(() => {
    if (!materialId) { setPdf(null); setDetail(null); return undefined; }
    let cancelled = false;
    setLoading(true); setError("");
    materialApi.detail(materialId).then(async (nextDetail) => {
        if (cancelled) return;
        setDetail(nextDetail);
        const blob = await materialApi.preview(materialId);
        const data = await blob.arrayBuffer();
        const nextPdf = await pdfjs.getDocument({ data }).promise;
        if (cancelled) return;
        setPdf(nextPdf);
        setPage(Math.min(Math.max(Number(target?.page_number) || 1, 1), nextPdf.numPages));
      }).catch((err) => !cancelled && setError(err.message)).finally(() => !cancelled && setLoading(false));
    return () => { cancelled = true; };
  }, [materialId]);

  useEffect(() => { if (pdf) setPage(Math.min(Math.max(Number(target?.page_number) || 1, 1), pdf.numPages)); }, [pdf, target?.page_number, target?.chunk_index]);
  useEffect(() => {
    if (!pdf || !canvasRef.current) return undefined;
    let cancelled = false;
    (async () => {
      const pdfPage = await pdf.getPage(page);
      const viewport = pdfPage.getViewport({ scale });
      const canvas = canvasRef.current;
      const ratio = window.devicePixelRatio || 1;
      canvas.width = Math.floor(viewport.width * ratio); canvas.height = Math.floor(viewport.height * ratio);
      canvas.style.width = `${viewport.width}px`; canvas.style.height = `${viewport.height}px`;
      renderRef.current?.cancel();
      renderRef.current = pdfPage.render({ canvasContext: canvas.getContext("2d"), viewport, transform: ratio === 1 ? null : [ratio, 0, 0, ratio, 0, 0] });
      try { await renderRef.current.promise; } catch (err) { if (!cancelled && err?.name !== "RenderingCancelledException") setError(err.message); }
    })();
    return () => { cancelled = true; };
  }, [pdf, page, scale]);

  async function download() {
    try {
      const blob = await materialApi.download(materialId); const url = URL.createObjectURL(blob); const link = document.createElement("a");
      link.href = url; link.download = detail?.title || target?.title || "material"; link.click(); URL.revokeObjectURL(url);
    } catch (err) { setError(err.message); }
  }

  if (!target) return <aside className={`panel preview-panel ${className}`}><EmptyState icon={FileText} title="打开一份资料">点击资料或引用角标，在这里阅读完整原文。</EmptyState></aside>;
  return <aside className={`panel preview-panel ${className}`} aria-label="资料预览">
    <header className="preview-header"><div><span className="eyebrow">Source</span><h3>{detail?.title || target.title || "资料预览"}</h3></div><div className="preview-actions"><button className="icon-button" title="下载原文件" onClick={download}><Download size={17} /></button>{onClose && <button className="icon-button preview-close" title="关闭" onClick={onClose}><X size={17} /></button>}</div></header>
    {error && <Notice type="error">{error}</Notice>}{loading && <LoadingLine>正在准备文件预览...</LoadingLine>}
    {pdf && <><div className="preview-toolbar"><button className="icon-button" disabled={page <= 1} onClick={() => setPage((v) => v - 1)}><ChevronLeft size={17} /></button><span>第 {page} / {pdf.numPages} 页</span><button className="icon-button" disabled={page >= pdf.numPages} onClick={() => setPage((v) => v + 1)}><ChevronRight size={17} /></button><span className="toolbar-spacer" /><button className="icon-button" disabled={scale <= .7} onClick={() => setScale((v) => Math.max(.7, v - .15))}><Minus size={17} /></button><span>{Math.round(scale * 100)}%</span><button className="icon-button" disabled={scale >= 2} onClick={() => setScale((v) => Math.min(2, v + .15))}><Plus size={17} /></button></div>{excerpt && <div className="citation-excerpt"><strong>引用原文</strong><mark>{excerpt}</mark></div>}<div className="pdf-viewport"><canvas ref={canvasRef} /></div></>}
    {!loading && !pdf && detail?.raw_text && <div className="text-preview">{detail.raw_text}</div>}
  </aside>;
}
