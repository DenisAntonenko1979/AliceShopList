from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

_RU_MONTHS = (
    "",
    "янв",
    "фев",
    "мар",
    "апр",
    "мая",
    "июн",
    "июл",
    "авг",
    "сен",
    "окт",
    "ноя",
    "дек",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_list_title(tz_name: str = "Asia/Almaty", suffix: int = 0) -> str:
    try:
        now = datetime.now(ZoneInfo(tz_name))
    except Exception:
        now = datetime.now()
    base = f"Покупки {now.day} {_RU_MONTHS[now.month]}"
    return f"{base} #{suffix}" if suffix >= 2 else base


def normalize_name(name: str) -> str:
    """Нормализация имени товара для сопоставления дубликатов и справочника."""
    s = re.sub(r"\s+", " ", (name or "").strip().lower())
    return s.replace("ё", "е")


def display_capitalize(name: str) -> str:
    s = re.sub(r"\s+", " ", (name or "").strip())
    if not s:
        return ""
    return s[0].upper() + s[1:]


def stem_ru(word: str) -> str:
    """Лёгкий стеммер для сопоставления падежей ('молока' -> 'молок')."""
    w = normalize_name(word)
    if len(w) <= 3:
        return w
    for suffix in (
        "ами", "ями", "ому", "ему", "ого", "его", "ими", "ыми",
        "ов", "ев", "ей", "ам", "ям", "ах", "ях", "ом", "ем", "ой", "ей", "ий", "ый",
        "а", "я", "у", "ю", "ы", "и", "е", "о",
    ):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            return w[: -len(suffix)]
    return w


def damerau_levenshtein(a: str, b: str) -> int:
    """Расстояние Дамерау-Левенштейна (опечатки, пропуски, лишние и переставленные буквы)."""
    la, lb = len(a), len(b)
    if a == b:
        return 0
    if la == 0:
        return lb
    if lb == 0:
        return la
    d = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        d[i][0] = i
    for j in range(lb + 1):
        d[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[la][lb]


def is_typo_match(query: str, target: str) -> bool:
    """Безопасное сопоставление опечаток ('сол'->'соль', 'прашуто'->'прошутто').

    Не путает короткие разные слова вроде 'лук'/'лак' или 'сыр'/'сок'.
    """
    q = normalize_name(query)
    t = normalize_name(target)
    if not q or not t:
        return False
    if q == t:
        return True
    if len(q.split()) != len(t.split()):
        return False
    for qw, tw in zip(q.split(), t.split()):
        if qw == tw or stem_ru(qw) == stem_ru(tw):
            continue
        max_len = max(len(qw), len(tw))
        if max_len < 4:
            return False
        dist = damerau_levenshtein(qw, tw)
        if dist == 1 and qw[0] == tw[0]:
            continue
        if max_len >= 7 and dist <= 2 and qw[0] == tw[0]:
            continue
        return False
    return True


def fuzzy_name_match(query: str, target: str) -> bool:
    q = normalize_name(query)
    t = normalize_name(target)
    if not q or not t:
        return False
    if q == t or q in t or t in q or is_typo_match(q, t):
        return True
    q_words = [stem_ru(w) for w in q.split() if len(w) >= 2]
    t_words = [stem_ru(w) for w in t.split() if len(w) >= 2]
    if not q_words or not t_words:
        return False
    return all(any(qw == tw or tw.startswith(qw) or qw.startswith(tw) for tw in t_words) for qw in q_words)
