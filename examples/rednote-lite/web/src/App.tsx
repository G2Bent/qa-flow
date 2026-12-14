import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  api,
  clearSession,
  currentLang,
  saveSession,
  savedUser,
  type NoteCard,
  type NoteDetail,
  type User,
} from "./api";

type Route =
  | { name: "feed" }
  | { name: "note"; id: string }
  | { name: "publish" }
  | { name: "collections" };

const TAGS = ["美食", "旅行", "穿搭", "数码"] as const;

function errText(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  return "请求失败，请稍后重试";
}

/* ------------------------------------------------------------------ 登录 */

function LoginPage({ onLogin }: { onLogin: (u: User) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await api.login(username.trim(), password);
      saveSession(res.token, res.user);
      onLogin(res.user);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <form className="card login" onSubmit={submit}>
        <h1>rednote-lite</h1>
        <p className="muted">示例站点 · 账号 alice / alice123</p>
        <label>
          用户名
          <input
            data-testid="login-username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
          />
        </label>
        <label>
          密码
          <input
            data-testid="login-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
        </label>
        <button data-testid="login-submit" type="submit" disabled={busy}>
          {busy ? "登录中…" : "登录"}
        </button>
        {error && (
          <p className="error" data-testid="login-error">
            {error}
          </p>
        )}
      </form>
    </div>
  );
}

/* ------------------------------------------------------------------ 首页 */

function FeedPage({ onOpen }: { onOpen: (id: string) => void }) {
  const [items, setItems] = useState<NoteCard[]>([]);
  const [cursor, setCursor] = useState<number | null>(0);
  const [sort, setSort] = useState<"latest" | "hottest">("latest");
  const [tag, setTag] = useState<string>("");
  const [q, setQ] = useState("");
  const [appliedQ, setAppliedQ] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // sort / tag / 已应用的搜索词变化时重新拉第一页
  useEffect(() => {
    let alive = true;
    setLoading(true);
    api
      .feed({ limit: 10, sort, tag, q: appliedQ })
      .then((page) => {
        if (!alive) return;
        setItems(page.items);
        setCursor(page.nextCursor);
        setError("");
      })
      .catch((err) => alive && setError(errText(err)))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [sort, tag, appliedQ]);

  function search() {
    if (!q.trim()) {
      // 空关键词不发请求：这一条前端自己就能判定，不该依赖后端返回
      setError("请输入搜索关键词");
      return;
    }
    setError("");
    setAppliedQ(q.trim());
  }

  async function loadMore() {
    if (cursor === null) return;
    setLoading(true);
    try {
      const page = await api.feed({ cursor, limit: 10, sort, tag, q: appliedQ });
      setItems((prev) => [...prev, ...page.items]);
      setCursor(page.nextCursor);
    } catch (err) {
      setError(errText(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="feed">
      <div className="toolbar">
        <input
          data-testid="feed-search-input"
          placeholder="搜索笔记"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <button data-testid="feed-search-submit" onClick={search}>
          搜索
        </button>
        <div className="sort">
          <button
            data-testid="feed-sort-latest"
            className={sort === "latest" ? "active" : ""}
            onClick={() => setSort("latest")}
          >
            最新
          </button>
          <button
            data-testid="feed-sort-hottest"
            className={sort === "hottest" ? "active" : ""}
            onClick={() => setSort("hottest")}
          >
            最热
          </button>
        </div>
      </div>

      <div className="tags">
        <button data-testid="feed-tag-all" className={tag === "" ? "chip active" : "chip"} onClick={() => setTag("")}>
          全部
        </button>
        {TAGS.map((t) => (
          <button
            key={t}
            data-testid={`feed-tag-${t}`}
            className={tag === t ? "chip active" : "chip"}
            onClick={() => setTag(t)}
          >
            {t}
          </button>
        ))}
      </div>

      {error && (
        <p className="error" data-testid="feed-error">
          {error}
        </p>
      )}

      <ul className="cards" data-testid="feed-list">
        {items.map((n) => (
          <li key={n.id} data-testid="feed-item" data-note-id={n.id} onClick={() => onOpen(n.id)}>
            <h3 data-testid="feed-item-title">{n.title}</h3>
            <p className="muted">
              {n.authorName} · {n.tags.join(" ")}
            </p>
            <p className="likes">
              ♥ <span data-testid="feed-item-like">{n.likeCount}</span>
            </p>
          </li>
        ))}
      </ul>

      {!loading && items.length === 0 && !error && (
        <p className="muted" data-testid="feed-empty">
          没有找到笔记
        </p>
      )}

      {cursor !== null ? (
        <button data-testid="feed-more" onClick={loadMore} disabled={loading}>
          {loading ? "加载中…" : "加载更多"}
        </button>
      ) : (
        <p className="muted" data-testid="feed-end">
          没有更多了
        </p>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ 详情 */

function NotePage({ id, onBack }: { id: string; onBack: () => void }) {
  const [note, setNote] = useState<NoteDetail | null>(null);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [commentError, setCommentError] = useState("");

  useEffect(() => {
    api
      .note(id)
      .then(setNote)
      .catch((err) => setError(errText(err)));
  }, [id]);

  async function toggleLike() {
    if (!note) return;
    try {
      const res = await api.like(note.id);
      setNote({ ...note, liked: res.liked, likeCount: res.likeCount });
    } catch (err) {
      setError(errText(err));
    }
  }

  async function toggleCollect() {
    if (!note) return;
    try {
      const res = await api.collect(note.id);
      setNote({ ...note, collected: res.collected });
    } catch (err) {
      setError(errText(err));
    }
  }

  async function submitComment(e: React.FormEvent) {
    e.preventDefault();
    if (!note) return;
    setCommentError("");
    try {
      await api.comment(note.id, comment);
      const fresh = await api.note(note.id);
      setNote(fresh);
      setComment("");
    } catch (err) {
      setCommentError(errText(err));
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!note) return <p className="muted">加载中…</p>;

  return (
    <article className="note">
      <button className="link" onClick={onBack}>
        ← 返回
      </button>
      <h2 data-testid="note-title">{note.title}</h2>
      <p className="muted">
        {note.authorName} · {note.tags.join(" ")}
      </p>
      <p data-testid="note-created-at" className="muted">
        {note.createdAtLabel}
      </p>
      <p data-testid="note-content">{note.content}</p>

      <div className="actions">
        <button data-testid="note-like" className={note.liked ? "active" : ""} onClick={toggleLike}>
          {note.liked ? "已赞" : "点赞"} <span data-testid="note-like-count">{note.likeCount}</span>
        </button>
        <button data-testid="note-collect" className={note.collected ? "active" : ""} onClick={toggleCollect}>
          {note.collected ? "已收藏" : "收藏"}
        </button>
      </div>

      <h3>评论（{note.comments.length}）</h3>
      <ul data-testid="note-comments">
        {note.comments.map((c) => (
          <li key={c.id} data-testid="note-comment-item">
            <strong>{c.authorName}</strong>：{c.content}
          </li>
        ))}
      </ul>

      <form className="comment-form" onSubmit={submitComment}>
        <textarea
          data-testid="note-comment-input"
          placeholder="说点什么…"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        <button data-testid="note-comment-submit" type="submit">
          发布评论
        </button>
        {commentError && (
          <p className="error" data-testid="note-comment-error">
            {commentError}
          </p>
        )}
      </form>
    </article>
  );
}

/* ------------------------------------------------------------------ 发布 */

function PublishPage({ onPublished }: { onPublished: (id: string) => void }) {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tags, setTags] = useState("");
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res = await api.publish({
        title,
        content,
        tags: tags
          .split(/[,，\s]+/)
          .map((t) => t.trim())
          .filter(Boolean),
      });
      onPublished(res.id);
    } catch (err) {
      setError(errText(err));
    }
  }

  return (
    <form className="card publish" onSubmit={submit}>
      <h2>发布笔记</h2>
      <label>
        标题（最多 30 字）
        <input data-testid="publish-title" value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label>
        正文（最多 1000 字）
        <textarea data-testid="publish-content" value={content} onChange={(e) => setContent(e.target.value)} />
      </label>
      <label>
        标签（逗号分隔，最多 3 个）
        <input data-testid="publish-tags" value={tags} onChange={(e) => setTags(e.target.value)} />
      </label>
      <button data-testid="publish-submit" type="submit">
        发布
      </button>
      {error && (
        <p className="error" data-testid="publish-error">
          {error}
        </p>
      )}
    </form>
  );
}

/* ------------------------------------------------------------------ 收藏 */

function CollectionsPage({ onOpen }: { onOpen: (id: string) => void }) {
  const [items, setItems] = useState<NoteCard[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .collections()
      .then((res) => setItems(res.items))
      .catch((err) => setError(errText(err)));
  }, []);

  return (
    <div>
      <h2>我的收藏</h2>
      {error && <p className="error">{error}</p>}
      {items.length === 0 ? (
        <p className="muted" data-testid="collections-empty">
          还没有收藏
        </p>
      ) : (
        <ul className="cards" data-testid="collections-list">
          {items.map((n) => (
            <li key={n.id} data-testid="collections-item" data-note-id={n.id} onClick={() => onOpen(n.id)}>
              <h3>{n.title}</h3>
              <p className="muted">{n.authorName}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ 外壳 */

export default function App() {
  const [user, setUser] = useState<User | null>(savedUser());
  const [route, setRoute] = useState<Route>({ name: "feed" });

  const nav = useMemo(
    () => [
      { key: "feed" as const, label: "首页" },
      { key: "publish" as const, label: "发布" },
      { key: "collections" as const, label: "我的收藏" },
    ],
    [],
  );

  if (!user) return <LoginPage onLogin={setUser} />;

  function toggleLang() {
    // The locale is part of the URL so a QA run can drive it without a cookie dance.
    const url = new URL(window.location.href);
    if (url.searchParams.get("lang") === "en-US") url.searchParams.delete("lang");
    else url.searchParams.set("lang", "en-US");
    window.location.assign(url.toString());
  }

  function logout() {
    clearSession();
    setUser(null);
    setRoute({ name: "feed" });
  }

  return (
    <div className="app">
      <header>
        <strong className="brand">rednote-lite</strong>
        <nav>
          {nav.map((item) => (
            <button
              key={item.key}
              data-testid={`nav-${item.key}`}
              className={route.name === item.key ? "active" : ""}
              onClick={() => setRoute({ name: item.key })}
            >
              {item.label}
            </button>
          ))}
        </nav>
        <div className="who">
          <button data-testid="lang-toggle" className="link" onClick={toggleLang}>
            {currentLang() === "en-US" ? "中文" : "EN"}
          </button>
          <span data-testid="nav-user">{user.name}</span>
          <button data-testid="nav-logout" className="link" onClick={logout}>
            退出登录
          </button>
        </div>
      </header>

      <main>
        {route.name === "feed" && <FeedPage onOpen={(id) => setRoute({ name: "note", id })} />}
        {route.name === "note" && (
          <NotePage id={route.id} onBack={() => setRoute({ name: "feed" })} />
        )}
        {route.name === "publish" && (
          <PublishPage onPublished={(id) => setRoute({ name: "note", id })} />
        )}
        {route.name === "collections" && (
          <CollectionsPage onOpen={(id) => setRoute({ name: "note", id })} />
        )}
      </main>
    </div>
  );
}