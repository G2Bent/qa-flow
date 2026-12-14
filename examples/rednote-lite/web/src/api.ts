/** API 客户端：所有请求走相对路径 /api，令牌放 localStorage。 */

export interface User {
  id: string;
  username: string;
  name: string;
}

export interface NoteCard {
  id: string;
  title: string;
  tags: string[];
  authorName: string;
  likeCount: number;
  createdAt: string;
  /** Date already formatted for the request's locale — the UI never formats dates itself. */
  createdAtLabel?: string;
}

export interface FeedPage {
  items: NoteCard[];
  nextCursor: number | null;
  total: number;
  sort: "latest" | "hottest";
  q: string;
}

export interface Comment {
  id: string;
  authorName: string;
  content: string;
  createdAt: string;
}

export interface NoteDetail extends NoteCard {
  content: string;
  liked: boolean;
  collected: boolean;
  comments: Comment[];
}

const TOKEN_KEY = "rednote.token";
const USER_KEY = "rednote.user";

export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

export function token(): string {
  return localStorage.getItem(TOKEN_KEY) ?? "";
}

export function savedUser(): User | null {
  const raw = localStorage.getItem(USER_KEY);
  return raw ? (JSON.parse(raw) as User) : null;
}

export function saveSession(t: string, u: User): void {
  localStorage.setItem(TOKEN_KEY, t);
  localStorage.setItem(USER_KEY, JSON.stringify(u));
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

/**
 * The UI speaks whatever locale the page was opened with (`?lang=en-US`), and every
 * request carries it so the API formats dates and messages to match. Without this the
 * page and the API can disagree, which is the bug the i18n cases guard against.
 */
export function currentLang(): string {
  try {
    return new URLSearchParams(window.location.search).get("lang")?.trim() ?? "";
  } catch {
    return "";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token()) headers.Authorization = `Bearer ${token()}`;

  const lang = currentLang();
  const withLang = lang
    ? `${path}${path.includes("?") ? "&" : "?"}lang=${encodeURIComponent(lang)}`
    : path;
  const res = await fetch(`/api${withLang}`, { ...init, headers });
  const body = await res.json().catch(() => ({}));

  if (!res.ok) {
    const code = body?.error?.code ?? "UNKNOWN";
    // 401 统一清会话：让「登录态失效」只有一处处理逻辑
    if (res.status === 401 && code === "UNAUTHORIZED") clearSession();
    throw new ApiError(code, body?.error?.message ?? "请求失败", res.status);
  }
  return (body as { data: T }).data;
}

export const api = {
  login: (username: string, password: string) =>
    request<{ token: string; user: User }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  feed: (params: { cursor?: number; limit?: number; sort?: string; q?: string; tag?: string }) => {
    const search = new URLSearchParams();
    if (params.cursor !== undefined) search.set("cursor", String(params.cursor));
    if (params.limit !== undefined) search.set("limit", String(params.limit));
    if (params.sort) search.set("sort", params.sort);
    if (params.q) search.set("q", params.q);
    if (params.tag) search.set("tag", params.tag);
    return request<FeedPage>(`/feed?${search.toString()}`);
  },

  note: (id: string) => request<NoteDetail>(`/notes/${id}`),
  like: (id: string) => request<{ liked: boolean; likeCount: number }>(`/notes/${id}/like`, { method: "POST" }),
  collect: (id: string) => request<{ collected: boolean }>(`/notes/${id}/collect`, { method: "POST" }),
  comment: (id: string, content: string) =>
    request<Comment>(`/notes/${id}/comments`, { method: "POST", body: JSON.stringify({ content }) }),
  publish: (input: { title: string; content: string; tags: string[] }) =>
    request<{ id: string; title: string }>("/notes", { method: "POST", body: JSON.stringify(input) }),
  collections: () => request<{ items: NoteCard[] }>("/me/collections"),
};