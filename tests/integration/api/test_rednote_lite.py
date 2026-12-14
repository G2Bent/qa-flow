"""
rednote-lite · 接口用例（pytest + requests）

覆盖 02-functional-cases.md 里 execution_type = API 的 11 条：
TC-RN-006/009/010/015/016/017/018/019/020/021/023

运行方式（示例站在跑的前提下）：

    PATH=/tmp/qavenv/bin:$PATH \
    REDNOTE_API_URL=http://localhost:4000 \
    REDNOTE_USERNAME=alice REDNOTE_PASSWORD=alice123 \
    pytest tests/integration/api/test_rednote_lite.py -v

字段契约（也是 04-execution-manifest.json 里 field_matrix 引用的路径，改测试时同步改表）：

    GET  /api/feed                body.data.items[].likeCount / createdAt / id
                                  body.data.total
                                  body.data.nextCursor
    GET  /api/notes/{id}          body.data.liked
                                  body.data.likeCount
    POST /api/notes/{id}/like     body.data.liked
                                  body.data.likeCount
    POST /api/notes/{id}/comments body.data.content
                                  body.error.code
    POST /api/notes               body.data.title（长度上限 30）
                                  body.data.id
                                  body.data.tags
                                  body.error.code
"""
from __future__ import annotations

import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REDNOTE_API_URL", "http://localhost:4000").rstrip("/")
USERNAME = os.environ.get("REDNOTE_USERNAME", "alice")
PASSWORD = os.environ.get("REDNOTE_PASSWORD", "alice123")

SEED_TOTAL = 24
COMMENT_MAX = 200
TAG_MAX = 3
TITLE_MAX = 30


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def api() -> requests.Session:
    """每条用例前把服务端数据回滚到种子态，保证用例之间不互相污染。"""
    requests.post(f"{BASE_URL}/api/dev/reset", timeout=10).raise_for_status()
    return requests.Session()


@pytest.fixture()
def auth(api: requests.Session) -> dict[str, str]:
    res = api.post(
        f"{BASE_URL}/api/auth/login",
        json={"username": USERNAME, "password": PASSWORD},
        timeout=10,
    )
    assert res.status_code == 200, res.text
    token = res.json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


def feed(session: requests.Session, **params) -> dict:
    res = session.get(f"{BASE_URL}/api/feed", params=params, timeout=10)
    assert res.status_code == 200, res.text
    return res.json()["data"]


# ---------------------------------------------------------------------------
# 排序
# ---------------------------------------------------------------------------


def test_tc_rn_006_hottest_sorted_by_like_count(api):
    """TC-RN-006 最热按点赞数倒序；同赞时按 createdAt 倒序。"""
    data = feed(api, sort="hottest", limit=5)
    items = data["items"]
    assert len(items) == 5

    likes = [n["likeCount"] for n in items]
    assert likes == sorted(likes, reverse=True), f"点赞数不是非递增: {likes}"
    # 前 4 条同赞：次序由 createdAt 决定，不能靠插入顺序碰巧对上
    assert likes[:4] == [88, 88, 88, 88]
    created = [n["createdAt"] for n in items[:4]]
    assert created == sorted(created, reverse=True), f"同赞次序不是时间倒序: {created}"
    assert likes[4] == 42


# ---------------------------------------------------------------------------
# 搜索
# ---------------------------------------------------------------------------


def test_tc_rn_009_search_hits_title(api):
    """TC-RN-009 关键词命中标题。"""
    data = feed(api, q="n001")
    assert data["total"] == 1
    assert [n["id"] for n in data["items"]] == ["n001"]


def test_tc_rn_010_search_hits_content(api):
    """TC-RN-010 关键词命中正文（标题不含也要返回）。"""
    data = feed(api, q="第 7 条")
    ids = [n["id"] for n in data["items"]]
    assert "n007" in ids


# ---------------------------------------------------------------------------
# 点赞（不变量：点赞数 == 点赞集合大小）
# ---------------------------------------------------------------------------


def test_tc_rn_015_like_count_equals_like_set(api, auth):
    """TC-RN-015 点赞 / 取消后 likeCount 与 liked 状态始终自洽。"""
    base = api.get(f"{BASE_URL}/api/notes/n001", headers=auth, timeout=10).json()["data"]
    assert base["liked"] is False
    start = base["likeCount"]

    liked = api.post(f"{BASE_URL}/api/notes/n001/like", headers=auth, timeout=10).json()["data"]
    assert liked["liked"] is True
    assert liked["likeCount"] == start + 1

    # 该接口是 toggle（AC-06 只定义了「点赞 / 取消点赞」两态），所以再点一次是取消，
    # 而不是幂等地保持已赞。这里锁住的是「计数与 liked 状态永远同向变化」。
    again = api.post(f"{BASE_URL}/api/notes/n001/like", headers=auth, timeout=10).json()["data"]
    assert again["liked"] is False
    assert again["likeCount"] == start, "取消点赞后计数没有回到原点"

    # 再点回来，保证来回切换不会让计数漂移
    back = api.post(f"{BASE_URL}/api/notes/n001/like", headers=auth, timeout=10).json()["data"]
    assert back["liked"] is True
    assert back["likeCount"] == start + 1

    after = api.get(f"{BASE_URL}/api/notes/n001", headers=auth, timeout=10).json()["data"]
    assert after["likeCount"] == start + 1
    assert after["liked"] is True

    unliked = api.post(f"{BASE_URL}/api/notes/n001/like", headers=auth, timeout=10).json()["data"]
    assert unliked["liked"] is False
    assert unliked["likeCount"] == start


# ---------------------------------------------------------------------------
# 评论长度域 1 ~ 200
# ---------------------------------------------------------------------------


def test_tc_rn_016_comment_min_length(api, auth):
    """TC-RN-016 1 字评论可发布。"""
    res = api.post(
        f"{BASE_URL}/api/notes/n002/comments",
        json={"content": "好"},
        headers=auth,
        timeout=10,
    )
    assert res.status_code == 201, res.text
    body = res.json()["data"]
    assert body["content"] == "好"

    listed = api.get(f"{BASE_URL}/api/notes/n002", timeout=10).json()["data"]["comments"]
    assert any(c["id"] == body["id"] for c in listed), "新评论没出现在列表里"


def test_tc_rn_017_comment_max_length(api, auth):
    """TC-RN-017 200 字评论可发布且不被截断。"""
    content = "字" * COMMENT_MAX
    res = api.post(
        f"{BASE_URL}/api/notes/n002/comments",
        json={"content": content},
        headers=auth,
        timeout=10,
    )
    assert res.status_code == 201, res.text
    assert len(res.json()["data"]["content"]) == COMMENT_MAX


def test_tc_rn_018_empty_comment_rejected(api, auth):
    """TC-RN-018 纯空白评论被拒，错误码 COMMENT_EMPTY，列表不新增。"""
    before = len(api.get(f"{BASE_URL}/api/notes/n002", timeout=10).json()["data"]["comments"])
    res = api.post(
        f"{BASE_URL}/api/notes/n002/comments",
        json={"content": "   "},
        headers=auth,
        timeout=10,
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "COMMENT_EMPTY"

    after = len(api.get(f"{BASE_URL}/api/notes/n002", timeout=10).json()["data"]["comments"])
    assert after == before, "被拒绝的评论仍然写入了列表"


def test_tc_rn_019_too_long_comment_rejected(api, auth):
    """TC-RN-019 201 字被拒，错误码与空评论可区分。"""
    res = api.post(
        f"{BASE_URL}/api/notes/n002/comments",
        json={"content": "字" * (COMMENT_MAX + 1)},
        headers=auth,
        timeout=10,
    )
    assert res.status_code == 400
    code = res.json()["error"]["code"]
    assert code == "COMMENT_TOO_LONG"
    assert code != "COMMENT_EMPTY", "超长与空值共用错误码，前端无法给不同提示"


# ---------------------------------------------------------------------------
# 标签上限 3（边界 + 后端兜底）
# ---------------------------------------------------------------------------


def test_tc_rn_020_three_tags_allowed(api, auth):
    """TC-RN-020 恰好 3 个标签可发布并出现在最新首条。"""
    title = f"三标签 {uuid.uuid4().hex[:6]}"
    res = api.post(
        f"{BASE_URL}/api/notes",
        json={"title": title, "content": "正文", "tags": ["美食", "旅行", "穿搭"]},
        headers=auth,
        timeout=10,
    )
    assert res.status_code == 201, res.text
    note_id = res.json()["data"]["id"]
    assert len(res.json()["data"]["tags"]) == TAG_MAX

    latest = feed(api, sort="latest", limit=1)
    assert latest["items"][0]["id"] == note_id


def test_tc_rn_021_four_tags_rejected_by_backend(api, auth):
    """TC-RN-021 4 个标签被后端拒绝（前端置灰不等于后端拦住）。"""
    total_before = feed(api)["total"]
    res = api.post(
        f"{BASE_URL}/api/notes",
        json={"title": "四个标签", "content": "正文", "tags": ["美食", "旅行", "穿搭", "数码"]},
        headers=auth,
        timeout=10,
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "TOO_MANY_TAGS"
    assert feed(api)["total"] == total_before, "被拒绝的发布仍然创建了笔记"


# ---------------------------------------------------------------------------
# 标题长度上限 30
# ---------------------------------------------------------------------------


def test_tc_rn_023_too_long_title_rejected(api, auth):
    """TC-RN-023 31 字标题被拒，错误码与标签超限可区分。"""
    res = api.post(
        f"{BASE_URL}/api/notes",
        json={"title": "标" * (TITLE_MAX + 1), "content": "正文", "tags": ["美食"]},
        headers=auth,
        timeout=10,
    )
    assert res.status_code == 400
    code = res.json()["error"]["code"]
    assert code == "TITLE_TOO_LONG"
    assert code != "TOO_MANY_TAGS", "标题超长与标签超限共用错误码，定位成本上升"

# ---------------------------------------------------------------------------
# 多语言（AC-09）：语言从哪里来、怎么回显、未支持语言怎么回落
# ---------------------------------------------------------------------------


def test_tc_rn_025_unsupported_locale_falls_back_explicitly(api):
    """TC-RN-025 未支持的语言回落到默认语言，并在响应里说明。"""
    res = api.get(f"{BASE_URL}/api/notes/n001", params={"lang": "xx-YY"}, timeout=10)
    assert res.status_code == 200
    assert res.headers.get("Content-Language") == "zh-CN", "回落语言没有回显在 Content-Language"
    label = res.json()["data"]["createdAtLabel"]
    assert "年" in label, f"回落语言没有使用中文日期格式：{label}"


def test_tc_rn_027_locale_header_maps_a_regionless_tag(api):
    """TC-RN-027 `Accept-Language: en`（不带地区）映射到 en-US，而不是原样透传。"""
    res = api.get(
        f"{BASE_URL}/api/notes/n001",
        headers={"Accept-Language": "en"},
        timeout=10,
    )
    assert res.status_code == 200
    assert res.headers.get("Content-Language") == "en-US"
    assert res.json()["data"]["createdAtLabel"].startswith("Jan"), res.text


def test_tc_rn_026_same_instant_renders_per_locale(api):
    """TC-RN-026 同一时刻按语言渲染出不同日期文案，原始 ISO 不变。"""
    zh = api.get(f"{BASE_URL}/api/notes/n001", params={"lang": "zh-CN"}, timeout=10).json()["data"]
    en = api.get(f"{BASE_URL}/api/notes/n001", params={"lang": "en-US"}, timeout=10).json()["data"]
    assert zh["createdAt"] == en["createdAt"], "两种语言下的原始时间戳不应不同"
    assert zh["createdAtLabel"] != en["createdAtLabel"], "两种语言渲染出了同一个日期文案，等于没做本地化"
    assert "年" in zh["createdAtLabel"] and "年" not in en["createdAtLabel"]


def test_tc_rn_024_error_message_is_translated(api):
    """TC-RN-024 错误提示按语言输出，且错误码不随语言变化。"""
    zh = api.post(
        f"{BASE_URL}/api/auth/login",
        json={"username": "alice", "password": "wrong"},
        params={"lang": "zh-CN"},
        timeout=10,
    )
    en = api.post(
        f"{BASE_URL}/api/auth/login",
        json={"username": "alice", "password": "wrong"},
        params={"lang": "en-US"},
        timeout=10,
    )
    assert zh.status_code == en.status_code == 401
    assert zh.json()["error"]["code"] == en.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert zh.json()["error"]["message"] != en.json()["error"]["message"], "两种语言返回了同一条错误文案"
    assert en.json()["error"]["message"] == "Incorrect username or password"
    assert en.json()["error"]["localeFallback"] is False
