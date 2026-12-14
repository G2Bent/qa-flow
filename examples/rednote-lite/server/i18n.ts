/**
 * Minimal localisation layer for the demo site.
 *
 * It exists so the QA flow has a real i18n surface to test: a locale resolved from
 * `?lang=` or `Accept-Language`, a `Content-Language` response header, translated
 * error messages and locale-formatted dates. Any product behaves the same way, only
 * with more strings.
 *
 * Contract this file defines (and the cases assert):
 *   - a supported locale wins over the header
 *   - a region-less tag (`en`) maps onto the supported variant (`en-US`)
 *   - an unsupported tag falls back to the default locale, and says so in the header
 */

export const DEFAULT_LOCALE = "zh-CN";
export const SUPPORTED_LOCALES = ["zh-CN", "en-US"] as const;
export type Locale = (typeof SUPPORTED_LOCALES)[number];

/** `en` / `en-us` / `EN` → `en-US`; `zh` / `zh-hans` → `zh-CN`; anything else → null. */
export function normalizeLocale(raw: string | undefined | null): Locale | null {
  if (!raw) return null;
  const tag = raw.split(",")[0].trim().toLowerCase();
  if (!tag) return null;
  const base = tag.split("-")[0];
  if (base === "en") return "en-US";
  if (base === "zh") return "zh-CN";
  return null;
}

export interface ResolvedLocale {
  locale: Locale;
  requested: string;
  /** True when the request asked for something the product does not ship. */
  fallback: boolean;
}

/**
 * `explicit` is the `?lang=` query value, which takes precedence over the header:
 * a user who just clicked the language switch must not be sent back to whatever the
 * browser advertises.
 */
export function resolveLocale(
  explicit: string | undefined | null,
  acceptLanguage: string | undefined | null,
): ResolvedLocale {
  const fromQuery = normalizeLocale(explicit);
  if (fromQuery) return { locale: fromQuery, requested: String(explicit), fallback: false };
  const fromHeader = normalizeLocale(acceptLanguage);
  if (fromHeader) return { locale: fromHeader, requested: String(acceptLanguage).split(",")[0], fallback: false };
  if (!explicit && !acceptLanguage) {
    return { locale: DEFAULT_LOCALE, requested: "", fallback: false };
  }
  return { locale: DEFAULT_LOCALE, requested: String(explicit ?? acceptLanguage).split(",")[0], fallback: true };
}

type Message = string | ((count: number) => string);

/** One entry per error code the API can return; `%d`-style numbers come from LIMITS. */
const MESSAGES: Record<string, Record<Locale, Message>> = {
  UNAUTHORIZED: { "zh-CN": "请先登录", "en-US": "Please sign in first" },
  INVALID_CREDENTIALS: { "zh-CN": "用户名或密码错误", "en-US": "Incorrect username or password" },
  NOTE_NOT_FOUND: { "zh-CN": "笔记不存在", "en-US": "Note not found" },
  COMMENT_EMPTY: { "zh-CN": "评论内容不能为空", "en-US": "Comment cannot be empty" },
  COMMENT_TOO_LONG: {
    "zh-CN": (n) => `评论最多 ${n} 字`,
    "en-US": (n) => `A comment can be at most ${n} characters`,
  },
  TITLE_REQUIRED: { "zh-CN": "标题不能为空", "en-US": "Title is required" },
  TITLE_TOO_LONG: {
    "zh-CN": (n) => `标题最多 ${n} 字`,
    "en-US": (n) => `A title can be at most ${n} characters`,
  },
  CONTENT_REQUIRED: { "zh-CN": "正文不能为空", "en-US": "Body is required" },
  CONTENT_TOO_LONG: {
    "zh-CN": (n) => `正文最多 ${n} 字`,
    "en-US": (n) => `The body can be at most ${n} characters`,
  },
  TOO_MANY_TAGS: {
    "zh-CN": (n) => `标签最多 ${n} 个`,
    "en-US": (n) => `At most ${n} tags are allowed`,
  },
  INTERNAL: { "zh-CN": "服务异常", "en-US": "Service error" },
};

export function message(locale: Locale, code: string, limit?: number): string {
  const entry = MESSAGES[code]?.[locale] ?? MESSAGES.INTERNAL[locale];
  return typeof entry === "function" ? entry(limit ?? 0) : entry;
}

/**
 * Dates are the classic i18n trap: the same ISO instant has to read naturally per
 * locale, and the format is produced by the runtime's Intl data, not by string
 * concatenation. `en-US` gives `Jan 1, 2026`, `zh-CN` gives `2026年1月1日`.
 */
export function formatDate(locale: Locale, iso: string): string {
  return new Intl.DateTimeFormat(locale, {
    year: "numeric",
    month: locale === "zh-CN" ? "long" : "short",
    day: "numeric",
  }).format(new Date(iso));
}