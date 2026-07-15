const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

let unauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

function getToken() {
  return localStorage.getItem("study_token");
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  const isFormData = options.body instanceof FormData;
// Content-Type 自动处理，非 FormData 时默认设置为 application/json
  if (!isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
   // Token 自动添加
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json") ? await response.json() : null;
// 错误处理与未授权回调处理
  if (!response.ok) {
    const message = payload?.message || `请求失败 (${response.status})`;
    if (response.status === 401 || response.status === 403) unauthorizedHandler?.();
    throw new Error(message);
  }
// 统一数据提取逻辑，处理不同接口返回格式的差异
  if (payload && Object.prototype.hasOwnProperty.call(payload, "data")) return payload.data;
  return payload;
}

async function requestBlob(path) {
  const token = getToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response;
  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      response = await fetch(`${API_BASE_URL}${path}`, { headers });
      break;
    } catch (error) {
      if (attempt === 1) {
        throw new Error("资料文件加载失败，请确认后端服务正常后重试");
      }
      await new Promise((resolve) => setTimeout(resolve, 350));
    }
  }
  if (!response.ok) {
    // ... 错误处理
    let message = `请求失败 (${response.status})`;
    try {
      const payload = await response.json();
      message = payload?.message || message;
    } catch {}
    if (response.status === 401 || response.status === 403) unauthorizedHandler?.();
    throw new Error(message);
  }
  return response.blob();// 返回 Blob 而非 JSON
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body || {}) }),
  patch: (path, body) => request(path, { method: "PATCH", body: JSON.stringify(body || {}) }),
  delete: (path) => request(path, { method: "DELETE" }),
};

export const authApi = {
  login: (payload) => api.post("/auth/login", payload),
  register: (payload) => api.post("/auth/register", payload),
  logout: () => api.post("/auth/logout", {}),
};

export const courseApi = {
  list: ({ page = 1, pageSize = 20, search = "", status = "" } = {}) => {
    const params = new URLSearchParams({ page, page_size: pageSize });
    if (search) params.set("search", search);
    if (status) params.set("status", status);
    return api.get(`/courses?${params.toString()}`);
  },
  create: (payload) => api.post("/courses", payload),
  update: (id, payload) => api.patch(`/courses/${id}`, payload),
  remove: (id) => api.delete(`/courses/${id}`),
};

export const materialApi = {
  list: (courseId, { page = 1, pageSize = 50 } = {}) => {
    const params = new URLSearchParams({ page, page_size: pageSize });
    return api.get(`/courses/${courseId}/materials?${params.toString()}`);
  },
  search: ({ courseId = "", keyword = "", fileType = "", page = 1, pageSize = 50 } = {}) => {
    const params = new URLSearchParams({ page, page_size: pageSize });
    params.set("q", keyword);
    if (courseId) params.set("course_id", courseId);
    if (fileType) params.set("material_type", fileType);
    return api.get(`/search/materials?${params.toString()}`);
  },
  upload: (courseId, file) => {
    const form = new FormData();
    form.append("file", file);
    return api.post(`/courses/${courseId}/materials`, form);
  },
  detail: (id) => api.get(`/materials/${id}`),
  preview: (id) => requestBlob(`/materials/${id}/preview`),
  download: (id) => requestBlob(`/materials/${id}/download`),
  vectorize: (id) => api.post(`/materials/${id}/vectorize`, {}),
  remove: (id) => api.delete(`/materials/${id}`),
};

export const chatApi = {
  conversations: (courseId) => api.get(`/courses/${courseId}/chat?page=1&page_size=30`),
  messages: (courseId, conversationId) => api.get(`/courses/${courseId}/chat/${conversationId}`),
  send: (courseId, payload) => api.post(`/courses/${courseId}/chat`, payload),
  remove: (courseId, conversationId) => api.delete(`/courses/${courseId}/chat/${conversationId}`),
};

export const planApi = {
  list: (courseId, { page = 1, pageSize = 20 } = {}) => api.get(`/courses/${courseId}/plans?page=${page}&page_size=${pageSize}`),
  create: (courseId, payload) => api.post(`/courses/${courseId}/plans`, payload),
  detail: (courseId, planId) => api.get(`/courses/${courseId}/plans/${planId}`),
  updatePhase: (courseId, planId, phaseId, payload) => api.patch(`/courses/${courseId}/plans/${planId}/phases/${phaseId}`, payload),
  archive: (courseId, planId) => api.patch(`/courses/${courseId}/plans/${planId}/archive`, {}),
};

export const taskApi = {
  list: (courseId, { page = 1, pageSize = 50, status = "", priority = "", dueBefore = "", planId = "" } = {}) => {
    const params = new URLSearchParams({ page, page_size: pageSize });
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    if (dueBefore) params.set("due_before", dueBefore);
    if (planId) params.set("plan_id", planId);
    return api.get(`/courses/${courseId}/tasks?${params.toString()}`);
  },
  create: (courseId, payload) => api.post(`/courses/${courseId}/tasks`, payload),
  update: (courseId, taskId, payload) => api.patch(`/courses/${courseId}/tasks/${taskId}`, payload),
  remove: (courseId, taskId) => api.delete(`/courses/${courseId}/tasks/${taskId}`),
  batchCreate: (courseId, tasks) => api.post(`/courses/${courseId}/tasks/batch`, { tasks }),
};

export const userApi = {
  me: () => api.get("/users/me"),
  updateMe: (payload) => api.patch("/users/me", payload),
  dashboard: () => api.get("/users/me/dashboard"),
};
