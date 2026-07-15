import { useEffect, useMemo, useRef, useState } from "react";
import { Bot, MessageSquareText, Plus, Send, Trash2 } from "lucide-react";
import { chatApi } from "../api/client.js";
import { EmptyState, LoadingLine, Notice } from "../components/Feedback.jsx";
import { shortDate } from "../components/format.js";
import { useCourses } from "../context/CourseContext.jsx";
import MaterialPreview from "../components/MaterialPreview.jsx";

function uniqueCitations(message) {
  if (message.role !== "assistant" || !Array.isArray(message.citations)) return [];
  const seen = new Set();
  const legacySourceNumbers = [...String(message.content || "").matchAll(/\[来源(\d+)\]/g)]
    .map((match) => Number(match[1]))
    .filter((value, index, values) => values.indexOf(value) === index)
    .sort((a, b) => a - b);
  return message.citations.map((citation, index) => ({
    ...citation,
    source_number: citation.source_number || legacySourceNumbers[index] || index + 1,
  })).filter((citation) => {
    const key = `${message.id}-${citation.material_id}-${citation.chunk_index}-${citation.page_number || ""}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function renderInlineMarkdown(content, citations = [], onCitation) {
  const text = String(content || "");
  const pattern = /(\*\*([^*]+)\*\*|\*([^*]+)\*|\[来源(\d+)\])/g;
  const nodes = [];
  let lastIndex = 0;
  let match;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }

    if (match[4]) {
      const sourceNumber = Number(match[4]);
      const citation = citations.find((item) => Number(item.source_number) === sourceNumber)
        // Compatibility for conversations saved before source_number existed.
        || citations[sourceNumber - 1];
      nodes.push(<button key={`citation-${match.index}`} className="citation-marker" disabled={!citation} title={citation?.title || "引用来源"} onClick={() => citation && onCitation(citation)}>{match[4]}</button>);
    } else if (match[2]) {
      nodes.push(<strong key={`strong-${match.index}`}>{match[2]}</strong>);
    } else {
      nodes.push(<em key={`em-${match.index}`}>{match[3]}</em>);
    }

    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}

function MessageContent({ message, onCitation }) {
  if (message.role === "assistant") {
    return renderInlineMarkdown(message.content, uniqueCitations(message), onCitation);
  }

  return message.content;
}

export default function ChatPage() {
  const { currentCourse } = useCourses();
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [previewTarget, setPreviewTarget] = useState(null);
  const scrollRef = useRef(null);

  async function loadConversations() {
    if (!currentCourse) return;
    setLoading(true);
    setError("");
    try {
      const data = await chatApi.conversations(currentCourse.id);
      setConversations(data.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadMessages(id) {
    if (!currentCourse || !id) return;
    setActiveId(id);
    setError("");
    try {
      setMessages(await chatApi.messages(currentCourse.id, id));
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    setActiveId(null);
    setMessages([]);
    loadConversations();
  }, [currentCourse?.id]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  async function send(event) {
    event.preventDefault();
    if (!question.trim() || !currentCourse) return;
    const text = question.trim();
    setQuestion("");
    setSending(true);
    setError("");
    const tempUserMessage = { id: `u-${Date.now()}`, role: "user", content: text, citations: [] };
    setMessages((prev) => [...prev, tempUserMessage]);
    try {
      const data = await chatApi.send(currentCourse.id, { question: text, conversation_id: activeId });
      setActiveId(data.conversation_id);
      setMessages((prev) => [...prev, { id: data.message_id, role: "assistant", content: data.answer, citations: data.citations || [] }]);
      await loadConversations();
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  }

  async function removeConversation(id) {
    if (!confirm("删除这段对话？")) return;
    await chatApi.remove(currentCourse.id, id);
    if (activeId === id) {
      setActiveId(null);
      setMessages([]);
    }
    await loadConversations();
  }

  const activeTitle = useMemo(() => conversations.find((item) => item.id === activeId)?.title || "新的课程提问", [conversations, activeId]);

  if (!currentCourse) return <EmptyState icon={MessageSquareText} title="请选择课程">对话会基于当前课程资料回答。</EmptyState>;

  return (
    <section className={`chat-page ${previewTarget ? "has-preview" : ""}`}>
      <aside className="panel conversation-panel">
        <div className="section-heading compact"><div><span className="eyebrow">History</span><h2>对话记录</h2></div><button className="icon-button" onClick={() => { setActiveId(null); setMessages([]); }} title="新对话"><Plus size={17} /></button></div>
        {loading && <LoadingLine />}
        <div className="conversation-list">
          {conversations.map((conversation) => (
            <button key={conversation.id} className={`conversation-item ${activeId === conversation.id ? "active" : ""}`} onClick={() => loadMessages(conversation.id)}>
              <MessageSquareText size={16} />
              <span><strong>{conversation.title}</strong><small>{conversation.message_count} 条 · {shortDate(conversation.updated_at)}</small></span>
              <Trash2 size={15} onClick={(e) => { e.stopPropagation(); removeConversation(conversation.id); }} />
            </button>
          ))}
        </div>
      </aside>

      <div className="panel chat-panel">
        <div className="chat-header"><div><span className="eyebrow">{currentCourse.name}</span><h2>{activeTitle}</h2></div><Bot size={22} /></div>
        {error && <Notice type="error">{error}</Notice>}
        <div className="message-stream" ref={scrollRef}>
          {messages.length === 0 && <EmptyState icon={Bot} title="开始一段课程问答">上传课程资料后，就可以围绕资料提问。</EmptyState>}
          {messages.map((message) => {
            const citations = uniqueCitations(message);
            return (
              <article key={message.id} className={`message ${message.role}`}>
                <div className="message-bubble"><MessageContent message={message} onCitation={setPreviewTarget} /></div>
                {citations.length > 0 && (
                  <div className="citation-strip">{citations.map((citation, index) => <button key={`${message.id}-${citation.material_id}-${citation.chunk_index}-${index}`} onClick={() => setPreviewTarget(citation)}><span>{citation.source_number || index + 1}</span>{citation.title}{citation.page_number ? ` · 第 ${citation.page_number} 页` : ""}</button>)}</div>
                )}
              </article>
            );
          })}
          {sending && <LoadingLine>正在生成回答...</LoadingLine>}
        </div>
        <form className="chat-input" onSubmit={send}>
          <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={2} placeholder="向这门课的资料提一个问题" />
          <button className="primary-button" disabled={sending || !question.trim()}><Send size={17} />发送</button>
        </form>
      </div>
      {previewTarget && <MaterialPreview target={previewTarget} onClose={() => setPreviewTarget(null)} className="chat-preview" />}
    </section>
  );
}
