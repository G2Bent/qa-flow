/**
 * 种子数据 —— 确定性，不用随机数。
 *
 * 为什么必须确定性：行为快照（baseline）和用例断言都要能重复。一次随机，
 * diff 全是噪音；改动一次 seed，所有历史报告都无法复现。
 */

export type Tag = "美食" | "旅行" | "穿搭" | "数码";

export interface Note {
  id: string;
  title: string;
  content: string;
  tags: Tag[];
  authorId: string;
  authorName: string;
  likeCount: number;
  createdAt: string; // ISO
}

export interface Comment {
  id: string;
  noteId: string;
  authorName: string;
  content: string;
  createdAt: string;
}

export interface User {
  id: string;
  username: string;
  password: string;
  name: string;
}

export const USERS: User[] = [
  { id: "u1", username: "alice", password: "alice123", name: "Alice" },
  { id: "u2", username: "bob", password: "bob123", name: "Bob" },
];

const TAGS: Tag[] = ["美食", "旅行", "穿搭", "数码"];

/** 24 条固定笔记：id / 标题 / 标签 / 初始点赞数都是写死的。 */
export function seedNotes(): Note[] {
  const notes: Note[] = [];
  for (let i = 1; i <= 24; i += 1) {
    const id = `n${String(i).padStart(3, "0")}`;
    const tag = TAGS[(i - 1) % TAGS.length];
    // 点赞数刻意不成单调：最新排序与最热排序的结果必须不同，否则排序用例是假通过
    const likeCount = [7, 42, 13, 88, 2, 31][(i - 1) % 6];
    notes.push({
      id,
      title: `笔记 ${id} · ${tag}日常`,
      content: `这是第 ${i} 条示例笔记的正文，用于验证列表、详情、搜索与评论链路。`,
      tags: [tag],
      authorId: i % 2 === 0 ? "u2" : "u1",
      authorName: i % 2 === 0 ? "Bob" : "Alice",
      likeCount,
      // 时间倒序：i 越大越新
      createdAt: new Date(Date.UTC(2026, 0, 1, 0, 0, i)).toISOString(),
    });
  }
  return notes;
}

export function seedComments(): Comment[] {
  return [
    {
      id: "c001",
      noteId: "n001",
      authorName: "Bob",
      content: "第一条评论，用于验证详情页评论列表。",
      createdAt: new Date(Date.UTC(2026, 0, 2, 0, 0, 1)).toISOString(),
    },
    {
      id: "c002",
      noteId: "n001",
      authorName: "Alice",
      content: "第二条评论，验证多条评论的排序。",
      createdAt: new Date(Date.UTC(2026, 0, 2, 0, 0, 2)).toISOString(),
    },
  ];
}