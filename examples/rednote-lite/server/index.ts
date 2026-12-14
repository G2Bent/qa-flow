/**
 * 示例被测站点：极简图文社区 API。
 *
 * 设计约束（为了「可被 QA 流程真跑」）：
 *   - 每个业务规则都返回明确的 error.code，不靠 HTTP 状态码猜语义
 *   - 数据确定性：POST /api/dev/reset 可把状态打回种子态，重复跑用例结果一致
 *   - 认证走 Bearer token（内存会话），方便 Playwright / curl / pytest 三种驱动
 */

import express, { type NextFunction, type Request, type Response } from "express";
import cors from "cors";
import { randomUUID } from "node:crypto";
import { USERS } from "./seed.js";
import { formatDate, message, resolveLocale, type Locale } from "./i18n.js";
import {
  AppError,
  LIMITS,
  addComment,
  collections,
  createNote,
  feed,
  findNote,
  isCollected,
  isLiked,
  likeCount,
  listComments,
  reset,
  toggleCollect,
  state,
  toggleLike,
} from "./store.js";

const PORT = Number(process.env.PORT ?? 4000);
const app = express();
app.use(cors({ origin: true, credentials: true }));
app.use(express.json({ limit: "1mb" }));

// Every response states the locale it speaks, including fallbacks: a client that asked
// for `xx-YY` must be able to tell it got the default rather than guess from the text.
app.use((req, res, next) => {
  const explicit = typeof req.query.lang === "string" ? req.query.lang : undefined;
  res.setHeader("Content-Language", resolveLocale(explicit, req.header("accept-language")).locale);
  next();
});

/** 内存会话：token -> userId */
const sessions = new Map<string, string>();

function currentUser(req: Request): string {
  const header = req.header("authorization") ?? "";
  const token = header.replace(/^Bearer\s+/i, "").trim();
  const userId = token ? sessions.get(token) : undefined;
  if (!userId) throw new AppError(401, "UNAUTHORIZED", "请先登录");
  return userId;
}

/** Locale of this request; every response echoes it in `Content-Language`. */
function localeOf(req: Request): Locale {
  const explicit = typeof req.query.lang === "string" ? req.query.lang : undefined;
  return resolveLocale(explicit, req.header("accept-language")).locale;
}

const wrap =
  (handler: (req: Request, res: Response) => unknown) =>
  (req: Request, res: Response, next: NextFunction) => {
    try {
      handler(req, res);
    } catch (err) {
      next(err);
    }
  };

// ---------------------------------------------------------------- auth
app.post(
  "/api/auth/login",
  wrap((req, res) => {
    const { username, password } = req.body ?? {};
    const user = USERS.find((u) => u.username === username);
    if (!user || user.password !== password) {
      throw new AppError(401, "INVALID_CREDENTIALS", "用户名或密码错误");
    }
    const token = randomUUID();
    sessions.set(token, user.id);
    res.json({ data: { token, user: { id: user.id, username: user.username, name: user.name } } });
  }),
);

app.get(
  "/api/auth/me",
  wrap((req, res) => {
    const userId = currentUser(req);
    const user = USERS.find((u) => u.id === userId)!;
    res.json({ data: { id: user.id, username: user.username, name: user.name } });
  }),
);

// ---------------------------------------------------------------- feed
app.get(
  "/api/feed",
  wrap((req, res) => {
    const cursor = Number(req.query.cursor ?? 0) || 0;
    const limitRaw = Number(req.query.limit ?? LIMITS.pageSize) || LIMITS.pageSize;
    const limit = Math.min(Math.max(limitRaw, 1), LIMITS.pageSizeMax);
    const sort = (req.query.sort === "hottest" ? "hottest" : "latest") as "latest" | "hottest";
    const q = String(req.query.q ?? "");
    const tag = String(req.query.tag ?? "");
    const page = feed({ cursor, limit, sort, q, tag });
    res.json({
      data: {
        items: page.items.map((n) => ({
          id: n.id,
          title: n.title,
          tags: n.tags,
          authorName: n.authorName,
          likeCount: likeCount(n.id),
          createdAt: n.createdAt,
          createdAtLabel: formatDate(localeOf(req), n.createdAt),
        })),
        nextCursor: page.nextCursor,
        total: page.total,
        sort: page.sort,
        q: page.q,
      },
    });
  }),
);

// ---------------------------------------------------------------- notes
app.get(
  "/api/notes/:id",
  wrap((req, res) => {
    const note = findNote(req.params.id);
    // 详情接口允许匿名访问（未登录时 liked/collected 恒为 false）
    let userId = "";
    try {
      userId = currentUser(req);
    } catch {
      userId = "";
    }
    res.json({
      data: {
        ...note,
        likeCount: likeCount(note.id),
        createdAtLabel: formatDate(localeOf(req), note.createdAt),
        liked: userId ? isLiked(note.id, userId) : false,
        collected: userId ? isCollected(note.id, userId) : false,
        comments: listComments(note.id),
      },
    });
  }),
);

app.post(
  "/api/notes/:id/like",
  wrap((req, res) => {
    const userId = currentUser(req);
    res.json({ data: toggleLike(req.params.id, userId) });
  }),
);

app.post(
  "/api/notes/:id/collect",
  wrap((req, res) => {
    const userId = currentUser(req);
    res.json({ data: toggleCollect(req.params.id, userId) });
  }),
);

app.post(
  "/api/notes/:id/comments",
  wrap((req, res) => {
    const userId = currentUser(req);
    const comment = addComment(req.params.id, userId, req.body?.content);
    res.status(201).json({ data: comment });
  }),
);

app.post(
  "/api/notes",
  wrap((req, res) => {
    const userId = currentUser(req);
    const note = createNote(userId, req.body ?? {});
    res.status(201).json({ data: { id: note.id, title: note.title, tags: note.tags } });
  }),
);

app.get(
  "/api/me/collections",
  wrap((req, res) => {
    const userId = currentUser(req);
    res.json({ data: { items: collections(userId) } });
  }),
);

// ---------------------------------------------------------------- dev helpers
app.post("/api/dev/reset", (req, res) => {
  reset();
  // 默认连会话一起清，保证「全新环境」；带 keepSessions=1 时只回滚业务数据，
  // 便于端到端用例在每条用例前重置数据而不必重新登录。
  if (req.query.keepSessions !== "1") sessions.clear();
  res.json({ data: { ok: true } });
});

// ---------------------------------------------------------------- errors
app.use((err: unknown, req: Request, res: Response, _next: NextFunction) => {
  const explicit = typeof req.query.lang === "string" ? req.query.lang : undefined;
  const resolved = resolveLocale(explicit, req.header("accept-language"));
  const body = { locale: resolved.locale, requestedLocale: resolved.requested, localeFallback: resolved.fallback };
  if (err instanceof AppError) {
    res.status(err.status).json({
      error: { code: err.code, message: message(resolved.locale, err.code, errorLimit(err.code)), ...body },
    });
    return;
  }
  console.error(err);
  res.status(500).json({ error: { code: "INTERNAL", message: message(resolved.locale, "INTERNAL"), ...body } });
});

/** Upper bound that belongs in a translated message, read from the same LIMITS the rule uses. */
function errorLimit(code: string): number | undefined {
  switch (code) {
    case "COMMENT_TOO_LONG":
      return LIMITS.commentMax;
    case "TITLE_TOO_LONG":
      return LIMITS.titleMax;
    case "CONTENT_TOO_LONG":
      return LIMITS.contentMax;
    case "TOO_MANY_TAGS":
      return LIMITS.tagsMax;
    default:
      return undefined;
  }
}

app.listen(PORT, () => {
  // eslint-disable-next-line no-console
  console.log(`[rednote-lite] api listening on http://localhost:${PORT} (notes=${state.notes.length})`);
});