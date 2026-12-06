# -*- coding: utf-8 -*-
"""从转写正文提取关键词, 用于给输出文件/文件夹命名

两条路径:
  1. 配了 API Key -> 让模型给 3 个词(术语最准, 一次调用几分钱)
  2. 没配或失败  -> 字符 n-gram + TF-IDF 统计(不依赖分词库, 纯 sklearn)

为什么不用 jieba: 多一个分词词典依赖, 打包体积和首启加载都增加;
中文 2~4 字词的字符 n-gram 在"提取主题词"这个任务上够用。
"""
import re

from . import applog

# 高频虚词/口头语, 不参与关键词
STOP = set("""
的 了 是 在 我 有 和 就 不 人 都 一 一个 上 也 很 到 说 要 去 你 会 着 没有 看 好
自己 这 那 这个 那个 我们 他们 你们 什么 怎么 因为 所以 但是 然后 就是 还是 可以
如果 现在 时候 这样 那样 一下 一些 觉得 知道 应该 可能 其实 比较 非常 特别 真的
嗯 啊 呃 哦 唉 呀 吧 呢 吗 嘛 哈 那个 这个 对吧 是不是 有没有 就是说 然后呢
部分 内容 方面 情况 问题 东西 时间 地方 意思 方法 办法 事情 时候 地方 大家 一下
第一 第二 第三 首先 其次 最后 目前 现在 这里 那里 这样 那样 这种 那种
侧重 觉得 认为 推荐 关心 考虑 需要 喜欢 希望 打算 开始 结束 继续 发现 看到
这样说 说实话 其实呢 比较好 差不多 应该说 也就是 主要是 特别是 尤其是
""".split())

BAD_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


# 词首/词尾常见的虚字, 提词时剥掉: "年金险的" -> "年金险"
_HEAD = "的了是在和与就都也很有个这那我你他她它们"
_TAIL = "的了是在和与就都也很有个这那我你他她它们吧呢吗啊呀嘛"


def _clean_word(w: str) -> str:
    w = BAD_CHARS.sub("", w or "")
    w = w.strip("-_.,，。、")
    while len(w) > 2 and w[0] in _HEAD:
        w = w[1:]
    while len(w) > 2 and w[-1] in _TAIL:
        w = w[:-1]
    return w


def _valid(w: str) -> bool:
    if not (2 <= len(w) <= 8):
        return False
    if w in STOP:
        return False
    if re.fullmatch(r"[\d.\-]+", w):
        return False
    return True


def extract_by_stats(text: str, top_k: int = 3) -> list[str]:
    """纯统计提词: 长词优先 + 位置不重叠

    做法: 按 4 字 -> 3 字 -> 2 字依次统计片段,
    一个片段被选中后, 它在原文里的所有出现位置都标记为"已占用",
    后续片段不能与已占用位置重叠。
    这样能自然避开 "增额终 / 额终身" 这种互相错位的碎片,
    也不需要分词词典或 sklearn。
    """
    raw = re.sub(r"\[[\d:]+\]", " ", text or "")
    clean = re.sub(r"[^一-鿿a-zA-Z]", "", raw)
    if len(clean) < 40:
        return []

    claimed = [False] * len(clean)
    picked: list[str] = []

    for n in (4, 3, 2):
        counts: dict[str, int] = {}
        for i in range(len(clean) - n + 1):
            if any(claimed[i:i + n]):
                continue
            w = clean[i:i + n]
            if not _valid(w):
                continue
            counts[w] = counts.get(w, 0) + 1
        # 频次 × 长度 作为权重, 长词优先
        for w, c in sorted(counts.items(), key=lambda kv: -(kv[1] * len(kv[0]))):
            if c < 2:
                continue
            marked = False
            idx = 0
            while True:
                j = clean.find(w, idx)
                if j < 0:
                    break
                if not any(claimed[j:j + n]):
                    for k in range(j, j + n):
                        claimed[k] = True
                    marked = True
                idx = j + n
            if marked:
                wc = _clean_word(w)              # 剥掉首尾虚字再收
                if _valid(wc) and not any(wc in old or old in wc for old in picked):
                    picked.append(wc)
                if len(picked) >= top_k:
                    return picked
    return picked


def extract_by_llm(text: str, settings: dict, top_k: int = 3,
                   should_cancel=None) -> list[str]:
    """让大模型提词; 失败返回空列表, 由调用方回退统计法"""
    from .proofread import call_llm

    head = text[:3000]
    sys_p = ("你是中文内容编辑。读取用户给的文字记录，输出最能概括主题的"
             f"{top_k} 个中文关键词，用顿号分隔，不要序号、不要解释、不要标点以外的符号。"
             "每个词 2~6 个字，优先具体名词与专有名词。")
    try:
        out = call_llm(sys_p, head, settings, max_tokens=60,
                       retries=1, should_cancel=should_cancel)
    except Exception as e:
        applog.get().info("LLM 提词失败, 回退统计法: %s", str(e)[:80])
        return []
    words = []
    for raw in re.split(r"[、,，;；\s]+", out):
        w = _clean_word(raw)
        if _valid(w) and w not in words:
            words.append(w)
        if len(words) >= top_k:
            break
    return words


def extract(text: str, settings: dict | None = None, top_k: int = 3,
            should_cancel=None) -> list[str]:
    """关键词提取: 有 Key 走模型, 否则/失败走统计"""
    text = text or ""
    if len(text) < 20:
        return []
    key = ((settings or {}).get("api", {}) or {}).get("api_key", "")
    if key:
        words = extract_by_llm(text, settings or {}, top_k, should_cancel)
        if words:
            return words
    return extract_by_stats(text, top_k)


def build_suffix(words: list[str], max_len: int = 24) -> str:
    """把关键词拼成文件名后缀, 控制在长度上限内"""
    parts, total = [], 0
    for w in words:
        w = _clean_word(w)
        if not w:
            continue
        if total + len(w) + 1 > max_len:
            break
        parts.append(w)
        total += len(w) + 1
    return "-".join(parts)
