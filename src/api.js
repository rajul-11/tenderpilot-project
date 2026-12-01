import mock from "./data/mock.json";

const BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";
const USE_MOCK = import.meta.env.VITE_USE_MOCK === "true";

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

export const loadDemo = () => call("POST", "/demo/load", "POST /demo/load");
export const getAnalysis = (id) => call("POST", `/analyze/${id}`, "POST /analyze/1");
export const getMatch = (id) => call("POST", `/match/${id}`, "POST /match/1");
export const getChecklist = (id) => call("GET", `/checklist/${id}`, "GET /checklist/1");
export const getTasks = (id) => call("GET", `/tasks/${id}`, "GET /tasks/1");
export const getProposal = (id) => call("GET", `/proposal/${id}`, "GET /proposal/1");
export const pdfUrl = (id, page) => `${BASE}/tenders/${id}/pdf#page=${page}`;