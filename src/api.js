import mock from "./data/mock.json";
import profile from "./data/profile.json";

export const BASE = (import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000")
  .trim()
  .replace(/\/+$/, "");
export const USE_MOCK = (import.meta.env.VITE_USE_MOCK || "").trim() === "true";

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function call(method, path, mockKey) {
  if (USE_MOCK) {
    await wait(600);
    return mock[mockKey];
  }
  const res = await fetch(`${BASE}${path}`, { method });
  if (!res.ok) throw new Error(`Request failed: ${res.status}`);
  return res.json();
}

const clearCache = () => {
  try {
    Object.keys(sessionStorage)
      .filter((k) => k.startsWith("tp-analysis-"))
      .forEach((k) => sessionStorage.removeItem(k));
  } catch {
    /* storage blocked: ignore */
  }
};
export const loadDemo = () => {
  clearCache();
  return call("POST", "/demo/load", "POST /demo/load");
};
export const getAnalysis = (id, demo = false) =>
  call("POST", `/analyze/${id}${demo ? "?demo=true" : ""}`, "POST /analyze/1");
export const getMatch = (id) => call("POST", `/match/${id}`, "POST /match/1");
export const getChecklist = (id) => call("GET", `/checklist/${id}`, "GET /checklist/1");
export const getTasks = (id) => call("GET", `/tasks/${id}`, "GET /tasks/1");
export const getProposal = (id) => call("GET", `/proposal/${id}`, "GET /proposal/1");
export const pdfUrl = (id, page) => `${BASE}/tenders/${id}/pdf#page=${page}`;

export async function patchChecklistItem(id, itemId, changes) {
  if (USE_MOCK) {
    await wait(200);
    return null;
  }
  const res = await fetch(`${BASE}/checklist/${id}/items/${itemId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(changes),
  });
  if (!res.ok) throw new Error(`Request failed: ${res.status}`);
  return res.json();
}

export async function uploadChecklistFile(id, itemId, file) {
  if (USE_MOCK) {
    await wait(300);
    return null;
  }
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/checklist/${id}/items/${itemId}/upload`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) throw new Error(`Request failed: ${res.status}`);
  return res.json();
}

export async function uploadTender(file) {
  clearCache();
  if (USE_MOCK) {
    await wait(800);
    return { tender_id: 1, pages: 6 };
  }
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/upload`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
  return res.json();
}

export async function ensureProfile() {
  if (USE_MOCK) return;

  const check = await fetch(`${BASE}/profile`);
  if (check.ok) return;

  if (check.status === 409) {
    const res = await fetch(`${BASE}/profile`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile),
    });
    if (!res.ok) throw new Error(`Could not save profile: ${res.status}`);
    return;
  }

  throw new Error(`Profile check failed: ${check.status}`);
}

export async function patchTask(id, taskId, changes) {
  if (USE_MOCK) {
    await wait(200);
    return null;
  }
  const res = await fetch(`${BASE}/tasks/${id}/items/${taskId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(changes),
  });
  if (!res.ok) throw new Error(`Request failed: ${res.status}`);
  return res.json();
}