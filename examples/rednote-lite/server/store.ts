/**
 * 内存存储 + 业务规则。
 *
 * 规则集中在这里，路由只做参数搬运 —— 因为 QA 用例断言的是「规则」，
 * 规则散落在路由里就没法说清一条用例到底守的是哪条契约。
 */

import { seedComments, seedNotes, USERS, type Comment, type Note, type Tag } from "./seed.js";

export const LIMITS = {
  pageSize: 10,
  pageSizeMax: 20,
  commentMin: 1,
  commentMax: 200,
  titleMin: 1,
  titleMax: 30,
  contentMin: 1,
  contentMax: 1000,
  tagsMax: 3,
} as const;

export interface StoreState {
  notes: Note[];
  comments: Comment[];
  likes: Map<string, Set<string>>; // noteId -> userIds
  collects: Map<string, Set<string>>; // userId -> noteIds
  seq: number;
}

function fresh(): StoreState {
  const notes = seedNotes();
  const likes = new Map<string, Set<string>>();
  // 初始点赞数用「虚拟用户」填充，保证 likeCount 与 likes 集合长度一致
  for (const n of notes) {
    const set = new Set<string>();
    for (let k = 0; k < n.likeCount; k += 1) set.add(`seed-${k}`);
    likes.set(n.id, set);
  }
  return {
    notes,
    comments: seedComments(),
    likes,
    collects: new Map(),
    seq: 1000,
  };
}

export let state: StoreState = fresh();

export function reset(): void {
  state = fresh();
}

export class AppError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

export function findNote(id: string): Note {
  const note = state.notes.find((n) => n.id === id);
  if (!note) throw new AppError(404, "NOTE_NOT_FOUND", "笔记不存在");
  return note;
}

export function likeCount(noteId: string): number {
  return state.likes.get(noteId)?.size ?? 0;
}

export function isLiked(noteId: string, userId: string): boolean {
  return state.likes.get(noteId)?.has(userId) ?? false;
}

export function toggleLike(noteId: string, userId: string): { liked: boolean; likeCount: number } {
  findNote(noteId);
  const set = state.likes.get(noteId) ?? new Set<string>();
  const liked = !set.has(userId);
  if (liked) set.add(userId);
  else set.delete(userId);
  state.likes.set(noteId, set);
  return { liked, likeCount: set.size };
}

export function isCollected(noteId: string, userId: string): boolean {
  return state.collects.get(userId)?.has(noteId) ?? false;
}

export function toggleCollect(noteId: string, userId: string): { collected: boolean } {
  findNote(noteId);
  const set = state.collects.get(userId) ?? new Set<string>();
  const collected = !set.has(noteId);
  if (collected) set.add(noteId);
  else set.delete(noteId);
  state.collects.set(userId, set);
  return { collected };
}

export interface FeedQuery {
  cursor: number;
  limit: number;
  sort: "latest" | "hottest";
  q: string;
  tag: string;
}

export interface FeedPage {
  items: Note[];
  nextCursor: number | null;
  total: number;
  sort: "latest" | "hottest";
  q: string;
}

export function feed(query: FeedQuery): FeedPage {
  let items = [...state.notes];
  const q = query.q.trim().toLowerCase();
  if (q) {
    items = items.filter(
      (n) => n.title.toLowerCase().includes(q) || n.content.toLowerCase().includes(q),
    );
  }
  if (query.tag) items = items.filter((n) => n.tags.includes(query.tag as Tag));

  if (query.sort === "hottest") {
    // 点赞数降序；同赞按时间倒序，保证结果稳定可比
    items.sort((a, b) => likeCount(b.id) - likeCount(a.id) || b.createdAt.localeCompare(a.createdAt));
  } else {
    items.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  }

  const total = items.length;
  const start = Math.min(Math.max(query.cursor, 0), total);
  const page = items.slice(start, start + query.limit);
  const next = start + page.length < total ? start + page.length : null;
  return { items: page, nextCursor: next, total, sort: query.sort, q: query.q };
}

export function addComment(noteId: string, userId: string, raw: string): Comment {
  findNote(noteId);
  const content = (raw ?? "").trim();
  // 空与超长必须是两个不同的错误码：合并成一个，前端就只能提示同一句话
  if (content.length === 0) throw new AppError(400, "COMMENT_EMPTY", "评论内容不能为空");
  if (content.length > LIMITS.commentMax) {
    throw new AppError(400, "COMMENT_TOO_LONG", `评论最多 ${LIMITS.commentMax} 字`);
  }
  const user = USERS.find((u) => u.id === userId);
  const comment: Comment = {
    id: `c${(state.seq += 1)}`,
    noteId,
    authorName: user?.name ?? "匿名",
    content,
    createdAt: new Date().toISOString(),
  };
  state.comments.push(comment);
  return comment;
}

export function listComments(noteId: string): Comment[] {
  return state.comments
    .filter((c) => c.noteId === noteId)
    .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
}

export function createNote(
  userId: string,
  input: { title?: string; content?: string; tags?: string[] },
): Note {
  const title = (input.title ?? "").trim();
  const content = (input.content ?? "").trim();
  const tags = (input.tags ?? []).filter((t) => t.trim().length > 0);

  if (title.length < LIMITS.titleMin) throw new AppError(400, "TITLE_REQUIRED", "标题不能为空");
  if (title.length > LIMITS.titleMax) {
    throw new AppError(400, "TITLE_TOO_LONG", `标题最多 ${LIMITS.titleMax} 字`);
  }
  if (content.length < LIMITS.contentMin) {
    throw new AppError(400, "CONTENT_REQUIRED", "正文不能为空");
  }
  if (content.length > LIMITS.contentMax) {
    throw new AppError(400, "CONTENT_TOO_LONG", `正文最多 ${LIMITS.contentMax} 字`);
  }
  if (tags.length > LIMITS.tagsMax) {
    throw new AppError(400, "TOO_MANY_TAGS", `标签最多 ${LIMITS.tagsMax} 个`);
  }

  const user = USERS.find((u) => u.id === userId);
  const note: Note = {
    id: `n${(state.seq += 1)}`,
    title,
    content,
    tags: tags as Tag[],
    authorId: userId,
    authorName: user?.name ?? "匿名",
    likeCount: 0,
    createdAt: new Date().toISOString(),
  };
  state.notes.push(note);
  state.likes.set(note.id, new Set());
  return note;
}

export function collections(userId: string): Note[] {
  const ids = state.collects.get(userId) ?? new Set<string>();
  return state.notes.filter((n) => ids.has(n.id));
}