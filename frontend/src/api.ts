const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
let token: string | null = localStorage.getItem('researchiq_token');
export function setToken(value: string | null) { token = value; if (value) localStorage.setItem('researchiq_token', value); else localStorage.removeItem('researchiq_token'); }
async function req(path: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers || {});
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  const r = await fetch(API + path, { ...options, headers });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) { if (r.status === 401 && path !== '/api/auth/login' && path !== '/api/auth/register') { setToken(null); window.dispatchEvent(new Event('researchiq:unauthorized')); } throw new Error(d.detail || 'Request failed'); }
  return d;
}
export const api = {
  register: (name: string, email: string, password: string) => req('/api/auth/register', {method:'POST', body:JSON.stringify({name,email,password})}),
  login: (email: string, password: string) => req('/api/auth/login', {method:'POST', body:JSON.stringify({email,password})}),
  me: () => req('/api/auth/me'),
  list: () => req('/api/papers'), detail: (id: string) => req(`/api/papers/${id}`),
  upload: (file: File) => { const f = new FormData(); f.append('file', file); return req('/api/papers', {method:'POST',body:f}); },
  remove: (id: string) => req(`/api/papers/${id}`, {method:'DELETE'}),
  analyze: (id: string) => req(`/api/insights/${id}/analyze`, {method:'POST'}),
  chat: (id: string, question: string) => req(`/api/insights/${id}/chat`, {method:'POST',body:JSON.stringify({question})}),
  citations: (id: string) => req(`/api/insights/${id}/citations`, {method:'POST'}),
  compare: (paper_ids: string[]) => req('/api/insights/compare', {method:'POST',body:JSON.stringify({paper_ids})}),
  literature: (paper_ids: string[], topic: string) => req('/api/insights/literature-review', {method:'POST',body:JSON.stringify({paper_ids,topic})}),
  download: async (id: string, filename: string) => { const r = await fetch(`${API}/api/papers/${id}/download`, {headers: token ? {Authorization:`Bearer ${token}`} : {}}); if (!r.ok) throw new Error('Could not download this PDF.'); const blob = await r.blob(); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href=url; a.download=filename || 'research-paper.pdf'; a.click(); URL.revokeObjectURL(url); }
};
