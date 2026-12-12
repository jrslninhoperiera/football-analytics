"""Реестр лиг: какие лиги есть в проекте и где лежат их данные и артефакты.

Структура папок:
    data/leagues.json                 — реестр лиг
    data/aliases.json                 — сопоставление названий команд (ESPN → база)
    data/leagues/<slug>/matches.csv   — матчи лиги (26 колонок)
    build/leagues/<slug>/model.json   — обученная модель лиги
    dist/<slug>.html                  — страница лиги (готовый HTML)
    dist/index.html                   — страница лиги по умолчанию
"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
LEAGUES_JSON = os.path.join(DATA_DIR, "leagues.json")
ALIASES_JSON = os.path.join(DATA_DIR, "aliases.json")
BUILD_DIR = os.path.join(ROOT, "build")
DIST_DIR = os.path.join(ROOT, "dist")
BETS_CSV = os.path.join(ROOT, "bets.csv")

# Минимум матчей, чтобы строить страницу лиги (иначе рейтинги бессмысленны)
MIN_MATCHES_FOR_PAGE = 20

MATCH_COLUMNS = [
    "season", "date", "stage", "home_team", "away_team", "score_home", "score_away",
    "ht_score_home", "ht_score_away", "venue",
    "possession_home", "possession_away", "shots_home", "shots_away",
    "shots_on_target_home", "shots_on_target_away", "corners_home", "corners_away",
    "fouls_home", "fouls_away", "yellow_cards_home", "yellow_cards_away",
    "red_cards_home", "red_cards_away", "xg_home", "xg_away",
]


def load_registry() -> dict:
    with open(LEAGUES_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def save_registry(reg: dict) -> None:
    with open(LEAGUES_JSON, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)


def list_leagues() -> list[dict]:
    return list(load_registry().get("leagues", []))


def default_slug() -> str:
    reg = load_registry()
    return reg.get("default") or reg["leagues"][0]["slug"]


def get_league(slug: str) -> dict | None:
    for lg in list_leagues():
        if lg["slug"] == slug:
            return lg
    return None


def resolve_slug(name: str) -> str | None:
    """Ищет лигу по slug, короткому или полному названию."""
    key = (name or "").strip().lower()
    if not key:
        return None
    for lg in list_leagues():
        if key in {lg["slug"].lower(), lg["short"].lower(), lg["name"].lower()}:
            return lg["slug"]
    hits = [lg["slug"] for lg in list_leagues() if key in lg["name"].lower()]
    return hits[0] if len(hits) == 1 else None


def matches_path(slug: str) -> str:
    lg = get_league(slug)
    if lg is None:
        raise KeyError(f"Лига не найдена в реестре: {slug}")
    return os.path.join(ROOT, lg.get("csv") or f"data/leagues/{slug}/matches.csv")


def model_path(slug: str) -> str:
    return os.path.join(BUILD_DIR, "leagues", slug, "model.json")


def dashboard_path(slug: str) -> str:
    return os.path.join(DIST_DIR, f"{slug}.html")


def index_path() -> str:
    return os.path.join(DIST_DIR, "index.html")


def ensure_league_data(slug: str) -> str:
    """Создаёт пустой CSV лиги (с заголовком), если файла ещё нет."""
    path = matches_path(slug)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(",".join(MATCH_COLUMNS) + "\n")
    return path


def load_aliases() -> dict:
    if not os.path.exists(ALIASES_JSON):
        return {}
    with open(ALIASES_JSON, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def apply_alias(name: str, aliases: dict | None = None) -> str:
    aliases = aliases if aliases is not None else load_aliases()
    name = (name or "").strip()
    return aliases.get(name, name)


# ---------------------------------------------------------------- названия команд

CLUB_NOISE = {
    "fc", "cf", "afc", "sc", "ac", "club", "the", "cd", "sd", "ss", "us",
    "as", "sk", "fk", "bk", "if", "ff", "kf", "nk", "fk", "cs",
}


def norm_tokens(name: str) -> list[str]:
    """Нормализует название: убирает диакритику, пунктуацию и клубные слова-шум."""
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii")
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return [t for t in s.split() if t and t not in CLUB_NOISE]


def canonical_name(name: str, known: list[str], aliases: dict | None = None) -> str:
    """Приводит имя команды из внешнего источника к имени, уже принятому в базе.

    Сначала алиасы, потом точное совпадение (без регистра), потом сравнение
    по нормализованным токенам (Bodo/Glimt ≈ Bodø/Glimt, VfB Stuttgart ≈ Stuttgart),
    затем похожесть через difflib.
    """
    import difflib

    aliases = aliases if aliases is not None else load_aliases()
    cand = apply_alias(name, aliases).strip()
    if not known:
        return cand
    by_lower = {t.lower(): t for t in known}
    if cand.lower() in by_lower:
        return by_lower[cand.lower()]

    nt = norm_tokens(cand)
    if not nt:
        return cand
    nt_set = set(nt)

    subset_candidates = []
    for team in known:
        tt = norm_tokens(team)
        if not tt:
            continue
        tt_set = set(tt)
        if nt_set == tt_set:
            return team
        if nt_set <= tt_set or tt_set <= nt_set:
            smaller = nt if len(nt) <= len(tt) else tt
            if max((len(t) for t in smaller), default=0) >= 4:
                subset_candidates.append(team)
    if subset_candidates:
        a = " ".join(nt)
        return max(subset_candidates,
                   key=lambda t: difflib.SequenceMatcher(None, a, " ".join(norm_tokens(t))).ratio())

    a = " ".join(nt)
    best_ratio, best_team = 0.0, cand
    for team in known:
        b = " ".join(norm_tokens(team))
        ratio = difflib.SequenceMatcher(None, a, b).ratio()
        if ratio > best_ratio:
            best_ratio, best_team = ratio, team
    return best_team if best_ratio >= 0.88 else cand


def canonical_map(known: list[str], aliases: dict | None = None) -> dict[str, str]:
    """Строит отображение «команда → каноническое имя» внутри набора known.

    Сначала применяются алиасы, затем команды группируются по нормализованным
    токенам (Bodø/Glimt = Bodo/Glimt), затем группы с отношением подмножества
    и высокой похожестью объединяются (Stuttgart = VfB Stuttgart).
    """
    import difflib

    aliases = aliases if aliases is not None else load_aliases()
    groups: list[dict] = []
    for team in known:
        cand = apply_alias(team, aliases)
        nt = set(norm_tokens(cand))
        if not nt:
            continue
        placed = False
        for g in groups:
            if nt == g["tokens"]:
                g["members"].append(team)
                g["aliased"].append(cand)
                placed = True
                break
        if placed:
            continue
        best, best_ratio = None, 0.0
        for g in groups:
            if nt <= g["tokens"] or g["tokens"] <= nt:
                a = " ".join(sorted(nt))
                b = " ".join(sorted(g["tokens"]))
                ratio = difflib.SequenceMatcher(None, a, b).ratio()
                if ratio >= 0.8 and ratio > best_ratio:
                    best, best_ratio = g, ratio
        if best is not None:
            best["members"].append(team)
            best["aliased"].append(cand)
            best["tokens"] |= nt
        else:
            groups.append({"tokens": nt, "members": [team], "aliased": [cand]})

    out: dict[str, str] = {}
    for g in groups:
        rep = None
        candidates = set(g["members"]) | set(g["aliased"])
        for member in g["members"]:
            aliased = apply_alias(member, aliases)
            if aliased in candidates and aliased in known:
                rep = aliased
                break
        if rep is None:
            rep = g["aliased"][0]
        for member in g["members"]:
            out[member] = rep
    return out


def dedupe_key(date_str: str, home: str, away: str) -> tuple[str, str, str]:
    """Ключ матча, устойчивый к разным написаниям команд."""
    return (str(date_str)[:10], " ".join(norm_tokens(home)), " ".join(norm_tokens(away)))
