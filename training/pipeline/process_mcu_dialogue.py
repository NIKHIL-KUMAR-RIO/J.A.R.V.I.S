"""
MCU Dialogue Training Pipeline Processor for J.A.R.V.I.S.

Reads raw film transcripts from training/raw/, cleans transcription typos while
preserving canonical British cadence, extracts inline {cue} / [gloss] metadata,
assigns one of 6 situational context tags, writes structured JSONs to
training/parsed/, indexes Tier 2 lore into a dedicated table in
memory/knowledge.db (isolated from normal memory recall), and exports Tier 3
SFT JSONL datasets to training/dataset/ (without running fine-tuning).
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent.parent
RAW_DIR = BASE_DIR / "training" / "raw"
PARSED_DIR = BASE_DIR / "training" / "parsed"
DATASET_DIR = BASE_DIR / "training" / "dataset"
DB_PATH = BASE_DIR / "memory" / "knowledge.db"

VALID_CONTEXTS = (
    "[Garage Banter]",
    "[Flight Test]",
    "[System Diagnostics]",
    "[Combat / High Load]",
    "[Social / Gatekeeping]",
    "[Concern / Wellbeing]",
)

FILM_META = {
    "iron_man_1.txt": {"movie": "Iron Man (2008)", "slug": "iron_man_1"},
    "iron_man_2.txt": {"movie": "Iron Man 2 (2010)", "slug": "iron_man_2"},
    "the_avengers.txt": {"movie": "The Avengers (2012)", "slug": "the_avengers"},
    "iron_man_3.txt": {"movie": "Iron Man 3 (2013)", "slug": "iron_man_3"},
    "avengers_age_of_ultron.txt": {"movie": "Avengers: Age of Ultron (2015)", "slug": "avengers_age_of_ultron"},
}

# Explicit per-(slug, scene_number) situational tag and interaction classification
SCENE_OVERRIDES: Dict[Tuple[str, int], Tuple[str, str]] = {
    # Iron Man (2008)
    ("iron_man_1", 1): ("[System Diagnostics]", "tony_jarvis"),
    ("iron_man_1", 2): ("[Social / Gatekeeping]", "multi_party"),
    ("iron_man_1", 3): ("[Garage Banter]", "tony_jarvis"),
    ("iron_man_1", 4): ("[Flight Test]", "tony_jarvis"),
    ("iron_man_1", 5): ("[Garage Banter]", "tony_jarvis"),
    ("iron_man_1", 6): ("[Garage Banter]", "tony_jarvis"),
    ("iron_man_1", 7): ("[Combat / High Load]", "tony_jarvis"),
    ("iron_man_1", 8): ("[Social / Gatekeeping]", "tony_jarvis"),
    # Iron Man 2 (2010)
    ("iron_man_2", 1): ("[Concern / Wellbeing]", "tony_jarvis"),
    ("iron_man_2", 2): ("[System Diagnostics]", "tony_jarvis"),
    ("iron_man_2", 3): ("[Garage Banter]", "tony_jarvis"),
    ("iron_man_2", 4): ("[System Diagnostics]", "tony_jarvis"),
    ("iron_man_2", 5): ("[Social / Gatekeeping]", "tony_jarvis"),
    ("iron_man_2", 6): ("[Combat / High Load]", "tony_jarvis"),
    # Iron Man 3 (2013)
    ("iron_man_3", 1): ("[Flight Test]", "tony_jarvis"),
    ("iron_man_3", 2): ("[Concern / Wellbeing]", "tony_jarvis"),
    ("iron_man_3", 3): ("[System Diagnostics]", "tony_jarvis"),
    ("iron_man_3", 4): ("[Combat / High Load]", "multi_party"),
    ("iron_man_3", 5): ("[Concern / Wellbeing]", "tony_jarvis"),
    ("iron_man_3", 6): ("[System Diagnostics]", "multi_party"),
    ("iron_man_3", 7): ("[System Diagnostics]", "tony_jarvis"),
    ("iron_man_3", 8): ("[Combat / High Load]", "tony_jarvis"),
    ("iron_man_3", 9): ("[Combat / High Load]", "multi_party"),
    # The Avengers (2012)
    ("the_avengers", 1): ("[Social / Gatekeeping]", "tony_jarvis"),
    ("the_avengers", 2): ("[Combat / High Load]", "tony_jarvis"),
    ("the_avengers", 3): ("[Combat / High Load]", "tony_jarvis"),
    ("the_avengers", 4): ("[Combat / High Load]", "tony_jarvis"),
    ("the_avengers", 5): ("[Combat / High Load]", "tony_jarvis"),
    ("the_avengers", 6): ("[Concern / Wellbeing]", "multi_party"),
    # Avengers: Age of Ultron (2015)
    ("avengers_age_of_ultron", 1): ("[Combat / High Load]", "tony_jarvis"),
    ("avengers_age_of_ultron", 2): ("[Concern / Wellbeing]", "tony_jarvis"),
    ("avengers_age_of_ultron", 3): ("[System Diagnostics]", "tony_jarvis"),
    ("avengers_age_of_ultron", 4): ("[Social / Gatekeeping]", "multi_party"),
    ("avengers_age_of_ultron", 5): ("[Social / Gatekeeping]", "multi_party"),
    ("avengers_age_of_ultron", 6): ("[Social / Gatekeeping]", "tony_jarvis"),
    ("avengers_age_of_ultron", 7): ("[System Diagnostics]", "adversarial_lore"),
    ("avengers_age_of_ultron", 8): ("[Garage Banter]", "multi_party"),
}

SPEAKER_CANON = {
    "stark": "Tony Stark",
    "tony": "Tony Stark",
    "tony stark": "Tony Stark",
    "jarvis": "J.A.R.V.I.S.",
    "jarivs": "J.A.R.V.I.S.",
    "j.a.r.v.i.s.": "J.A.R.V.I.S.",
    "banner": "Bruce Banner",
    "bruce banner": "Bruce Banner",
    "ultron": "Ultron",
    "col": "James Rhodes",
    "col. rohdes": "James Rhodes",
    "col. rhodes": "James Rhodes",
    "captain america": "Steve Rogers",
    "maya": "Maya Hansen",
    "potts": "Pepper Potts",
    "pepper": "Pepper Potts",
    "kid": "Harley Keener",
    "her": "Unauthorized Visitor",
    "both": "Tony Stark & Bruce Banner",
}

TEXT_REPLACEMENTS = [
    (r"\bWelome\b", "Welcome"),
    (r"\bOrr\b", "Our"),
    (r"\bhomicidial\b", "homicidal"),
    (r"\bcontinues use\b", "continuous use"),
    (r"\bcongratulation on\b", "Congratulations on"),
    (r"\bfixed wind flight\b", "fixed-wing flight"),
    (r"\bmis potts\b", "Miss Potts"),
    (r"\bmiss potts\b", "Miss Potts"),
    (r"\bgoing oh here\b", "going on here"),
    (r"\boaky\b", "okay"),
    (r"\bheading towards network\b", "heading towards New York"),
    (r"\btowards network\b", "towards New York"),
    (r"\bwill loose power\b", "will lose power"),
    (r"\bPrasing\b", "Praising"),
    (r"\binterupts\b", "interrupts"),
    (r"\bbreaf\b", "brief"),
    (r"\b3000 degree Celsius\b", "3000 degrees Celsius"),
    (r"\bi'm\b", "I'm"),
    (r"\bi'll\b", "I'll"),
    (r"\bi've\b", "I've"),
    (r"\bi'd\b", "I'd"),
    (r"(?<![A-Za-z])i(?![A-Za-z])", "I"),
]

# Remove inline square-bracket glosses from spoken text while keeping metadata clean
INLINE_GLOSS_RE = re.compile(r"\s*\[([^\]]+)\]")
CURLY_NOTE_RE = re.compile(r"\{([^}]+)\}")

SFT_SYSTEM_TEMPLATE = (
    "You are J.A.R.V.I.S., a desktop AI assistant speaking exclusively in refined "
    "British English (Received Pronunciation), addressing the user as 'sir'. "
    "Respond as a hyper-competent peer with understated dry wit, gentle engineering "
    "pushback when warranted, strict truthfulness about tool outputs, and calm "
    "directness in serious or urgent moments. Context: {context}"
)


def _canon_speaker(raw: str) -> str:
    key = " ".join(raw.strip().lower().split())
    return SPEAKER_CANON.get(key, raw.strip().title())


def _clean_spoken_text(raw: str) -> Tuple[str, List[str], List[str]]:
    """Strip inline {cues} and [glosses], fix transcription typos, preserve canonical wording."""
    cues: List[str] = []
    glosses: List[str] = []

    def _collect_cue(m: re.Match) -> str:
        c = " ".join(m.group(1).strip().split())
        if c:
            cues.append(c)
        return ""

    def _collect_gloss(m: re.Match) -> str:
        g = " ".join(m.group(1).strip().split())
        if g:
            # Requirement 8: Pepper is Tony's partner in these films, not yet his wife.
            if "wife" in g.lower():
                g = "Tony Stark's partner (Pepper Potts)"
            glosses.append(g)
        return ""

    text = CURLY_NOTE_RE.sub(_collect_cue, raw)
    text = INLINE_GLOSS_RE.sub(_collect_gloss, text)

    for pattern, repl in TEXT_REPLACEMENTS:
        text = re.sub(pattern, repl, text)

    text = re.sub(r"\s+([,.?!])", r"\1", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return text, cues, glosses


def _clean_scene_title(raw: str) -> str:
    title = re.sub(r"^\s*scene\s*[-:]?\s*", "", raw.strip(), flags=re.IGNORECASE)
    title = " ".join(title.split())
    for pat, repl in ((r"\bbreaf\b", "brief"), (r"\btuff\b", "tough"), (r"\bphill coulsen\b", "Phil Coulson"),
                      (r"\bTaking to\b", "talking to"), (r"\bnetwork\b", "New York"), (r"\bjarvis\b", "JARVIS"),
                      (r"\bstark\b", "Stark"), (r"\bbanner\b", "Banner"), (r"\bultron\b", "Ultron")):
        title = re.sub(pat, repl, title, flags=re.IGNORECASE)
    if title:
        title = title[0].upper() + title[1:]
    return title


def _infer_context_tag(title: str, dialogue: List[Dict[str, Any]]) -> str:
    blob = (title + " " + " ".join(d.get("text", "") for d in dialogue)).lower()
    if any(k in blob for k in ("fight", "weapon", "missile", "battlefield", "extremis", "scepter", "thruster", "breach", "power reduced", "2%")):
        return "[Combat / High Load]"
    if any(k in blob for k in ("toxicity", "anxiety", "sleep", "malfunctioning", "distress", "one way ride", "barton", "alarm")):
        return "[Concern / Wellbeing]"
    if any(k in blob for k in ("authorized", "coulson", "guests", "banner", "pepper", "blocked number", "welcome home")):
        return "[Social / Gatekeeping]"
    if any(k in blob for k in ("flight", "altitude", "walk-around", "mk42", "calibrate")):
        return "[Flight Test]"
    if any(k in blob for k in ("scan", "query", "diagnostic", "database", "morning", "brief", "92%", "element")):
        return "[System Diagnostics]"
    return "[Garage Banter]"


def parse_raw_file(file_path: Path) -> Dict[str, Any]:
    meta = FILM_META.get(file_path.name, {
        "movie": file_path.stem.replace("_", " ").title(),
        "slug": file_path.stem,
    })
    movie_title = meta["movie"]
    slug = meta["slug"]
    lines = file_path.read_text(encoding="utf-8").splitlines()

    scene_header_re = re.compile(r"^\s*(\d+)\.\s*\[\s*(.+?)\s*\]\s*$")
    # Matches "Stark to Jarvis - text" or "stark - text" (note spaces around hyphen/dash)
    speaker_re = re.compile(r"^\s*([A-Za-z][A-Za-z.\s]{0,28}?)\s+-\s*(.*)$")
    cont_re = re.compile(r"^\s+-\s*(.+)$")

    scenes: List[Dict[str, Any]] = []
    cur_scene: Optional[Dict[str, Any]] = None
    last_turn: Optional[Dict[str, Any]] = None

    def _finalize_scene(sc: Dict[str, Any]) -> None:
        num = sc["scene_number"]
        override = SCENE_OVERRIDES.get((slug, num))
        if override:
            ctx, interaction = override
        else:
            ctx = _infer_context_tag(sc["title"], sc["dialogue"])
            speakers = {d["speaker"] for d in sc["dialogue"] if d["speaker"] != "Stage Direction"}
            interaction = "tony_jarvis" if speakers <= {"Tony Stark", "J.A.R.V.I.S."} else "multi_party"
        sc["context"] = ctx
        sc["interaction"] = interaction

        # Build clean, accurate scene note
        notes_str = "; ".join(sc["notes"]) if sc["notes"] else ""
        if any("Vision" in n for n in sc["notes"]):
            sc["summary"] = f"{movie_title} — {sc['title']} (Vision creation)."
        elif notes_str:
            sc["summary"] = f"{movie_title} — {sc['title']} ({notes_str})."
        else:
            sc["summary"] = f"{movie_title} — {sc['title']}."

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue

        m_scene = scene_header_re.match(raw_line)
        if m_scene:
            if cur_scene is not None:
                _finalize_scene(cur_scene)
                scenes.append(cur_scene)
            cur_scene = {
                "scene_number": int(m_scene.group(1)),
                "title": _clean_scene_title(m_scene.group(2)),
                "context": "",
                "interaction": "",
                "notes": [],
                "dialogue": [],
            }
            last_turn = None
            continue

        if cur_scene is None:
            continue

        # Whole-line stage note in { ... }
        if stripped.startswith("{") and stripped.endswith("}"):
            note = stripped[1:-1].strip()
            for pat, repl in ((r"\binterupts\b", "interrupts"), (r"\bstark\b", "Stark"), (r"\bjarvis\b", "JARVIS"),
                              (r"\bbanner\b", "Banner"), (r"\bultron\b", "Ultron")):
                note = re.sub(pat, repl, note, flags=re.IGNORECASE)
            cur_scene["dialogue"].append({"speaker": "Stage Direction", "recipient": "", "text": note, "cues": []})
            last_turn = None
            continue

        # Continuation line starting with whitespace + "-"
        m_cont = cont_re.match(raw_line)
        if m_cont:
            cleaned, cues, glosses = _clean_spoken_text(m_cont.group(1))
            if glosses:
                for g in glosses:
                    if g not in cur_scene["notes"]:
                        cur_scene["notes"].append(g)
            if last_turn is not None:
                if cleaned:
                    prev = last_turn["text"]
                    if prev and prev[-1] not in ".!?…":
                        prev += "."
                    last_turn["text"] = f"{prev} {cleaned}".strip()
                if cues:
                    last_turn["cues"].extend(cues)
                continue
            # Indented "-" line right after a {stage note} (e.g., IM1 Scene 5 news/Tony dialogue)
            if cleaned:
                if "benefit" in cleaned.lower() and "high society" in cleaned.lower():
                    cur_scene["dialogue"].append({"speaker": "Stage Direction", "recipient": "", "text": f"TV News: {cleaned}", "cues": cues})
                else:
                    turn = {"speaker": "Tony Stark", "recipient": "J.A.R.V.I.S.", "text": cleaned, "cues": cues}
                    cur_scene["dialogue"].append(turn)
                    last_turn = turn
            continue

        # Speaker line: "Speaker [to Recipient] - line"
        m_spk = speaker_re.match(raw_line)
        if m_spk:
            raw_who = m_spk.group(1).strip()
            raw_speech = m_spk.group(2).strip()
            if " to " in raw_who.lower():
                parts = re.split(r"\s+to\s+", raw_who, maxsplit=1, flags=re.IGNORECASE)
                speaker = _canon_speaker(parts[0])
                recipient = _canon_speaker(parts[1])
            else:
                speaker = _canon_speaker(raw_who)
                recipient = "Tony Stark" if speaker == "J.A.R.V.I.S." else "J.A.R.V.I.S."

            cleaned, cues, glosses = _clean_spoken_text(raw_speech)
            if glosses:
                for g in glosses:
                    if g not in cur_scene["notes"]:
                        cur_scene["notes"].append(g)
            turn = {
                "speaker": speaker,
                "recipient": recipient,
                "text": cleaned,
                "cues": cues,
            }
            cur_scene["dialogue"].append(turn)
            last_turn = turn
            continue

        # Fallback: narrative line without hyphen (e.g., "stark ran a query for finding thee person")
        cleaned, cues, glosses = _clean_spoken_text(stripped)
        if glosses:
            for g in glosses:
                if g not in cur_scene["notes"]:
                    cur_scene["notes"].append(g)
        if cleaned:
            cur_scene["dialogue"].append({"speaker": "Stage Direction", "recipient": "", "text": cleaned, "cues": cues})
        last_turn = None

    if cur_scene is not None:
        _finalize_scene(cur_scene)
        scenes.append(cur_scene)

    return {
        "movie": movie_title,
        "slug": slug,
        "source_file": file_path.name,
        "scene_count": len(scenes),
        "scenes": scenes,
    }


def index_tier2_knowledge_db(parsed_movies: List[Dict[str, Any]]) -> int:
    """
    Tier 2: Store all MCU scenes in a dedicated `mcu_film_dialogue` table in
    memory/knowledge.db — completely isolated from `facts` and `documents` so
    movie scenes never surface as personal facts about the user.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(str(DB_PATH), timeout=5.0) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS mcu_film_dialogue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                movie TEXT NOT NULL,
                slug TEXT NOT NULL,
                scene_number INTEGER NOT NULL,
                title TEXT NOT NULL,
                context_tag TEXT NOT NULL,
                interaction_type TEXT NOT NULL,
                summary TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(slug, scene_number)
            )
        """)
        # Clean out any old mcu rows if ever added to documents
        conn.execute("DELETE FROM documents WHERE source = 'mcu_dialogue'")

        for movie in parsed_movies:
            for sc in movie["scenes"]:
                dialogue_lines = []
                for d in sc["dialogue"]:
                    if d["speaker"] == "Stage Direction":
                        dialogue_lines.append(f"[{d['text']}]")
                    else:
                        dialogue_lines.append(f"{d['speaker']}: {d['text']}")
                content = "\n".join(dialogue_lines)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO mcu_film_dialogue
                        (movie, slug, scene_number, title, context_tag, interaction_type, summary, content, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        movie["movie"],
                        movie["slug"],
                        sc["scene_number"],
                        sc["title"],
                        sc["context"],
                        sc["interaction"],
                        sc["summary"],
                        content,
                        now_iso,
                    ),
                )
                count += 1
        conn.commit()
    return count


def export_tier3_jsonl(parsed_movies: List[Dict[str, Any]]) -> Tuple[int, int]:
    """
    Tier 3: Export standalone SFT JSONL datasets only (no fine-tuning triggered).
    Separates user-assistant scenes from adversarial/lore-only scenes (Ultron).
    """
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    main_path = DATASET_DIR / "jarvis_mcu_dataset.jsonl"
    lore_path = DATASET_DIR / "jarvis_mcu_lore_only.jsonl"

    main_rows: List[Dict[str, Any]] = []
    lore_rows: List[Dict[str, Any]] = []

    for movie in parsed_movies:
        for sc in movie["scenes"]:
            sys_msg = SFT_SYSTEM_TEMPLATE.format(context=sc["context"])
            messages: List[Dict[str, str]] = [{"role": "system", "content": sys_msg}]

            for d in sc["dialogue"]:
                spk = d["speaker"]
                txt = d["text"]
                if not txt:
                    continue
                if spk == "Stage Direction":
                    # Preserve crucial narrative context as bracketed cue if followed by assistant/user
                    continue
                if spk == "J.A.R.V.I.S.":
                    # Ensure strict user -> assistant alternation for SFT
                    if messages[-1]["role"] == "system":
                        messages.append({"role": "user", "content": f"[Scene: {sc['title']}]"})
                    elif messages[-1]["role"] == "assistant":
                        messages[-1]["content"] = f"{messages[-1]['content']} {txt}".strip()
                        continue
                    messages.append({"role": "assistant", "content": txt})
                else:
                    user_txt = txt if spk == "Tony Stark" else f"[{spk}]: {txt}"
                    if messages[-1]["role"] == "user":
                        messages[-1]["content"] = f"{messages[-1]['content']} {user_txt}".strip()
                    else:
                        messages.append({"role": "user", "content": user_txt})

            # Drop trailing unpaired user turn unless there is at least one assistant reply
            has_assistant = any(m["role"] == "assistant" for m in messages)
            if not has_assistant:
                continue

            record = {
                "movie": movie["movie"],
                "scene_number": sc["scene_number"],
                "scene": sc["title"],
                "context": sc["context"],
                "interaction": sc["interaction"],
                "messages": messages,
            }
            if sc["interaction"] == "adversarial_lore":
                lore_rows.append(record)
            else:
                main_rows.append(record)

    with open(main_path, "w", encoding="utf-8") as f:
        for row in main_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    with open(lore_path, "w", encoding="utf-8") as f:
        for row in lore_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    return len(main_rows), len(lore_rows)


def run_pipeline() -> None:
    PARSED_DIR.mkdir(parents=True, exist_ok=True)
    DATASET_DIR.mkdir(parents=True, exist_ok=True)

    ordered_files = [
        "iron_man_1.txt",
        "iron_man_2.txt",
        "the_avengers.txt",
        "iron_man_3.txt",
        "avengers_age_of_ultron.txt",
    ]

    parsed_movies: List[Dict[str, Any]] = []
    total_scenes = 0
    tag_counts: Dict[str, int] = {tag: 0 for tag in VALID_CONTEXTS}

    for fname in ordered_files:
        fpath = RAW_DIR / fname
        if not fpath.exists():
            print(f"[Pipeline] Missing raw file: {fpath}")
            continue
        parsed = parse_raw_file(fpath)
        parsed_movies.append(parsed)
        total_scenes += parsed["scene_count"]
        for sc in parsed["scenes"]:
            tag_counts[sc["context"]] = tag_counts.get(sc["context"], 0) + 1

        out_file = PARSED_DIR / f"{parsed['slug']}_parsed.json"
        out_file.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[Parsed] {parsed['movie']}: {parsed['scene_count']} scenes -> {out_file.name}")

    combined_out = PARSED_DIR / "mcu_all_parsed.json"
    combined_out.write_text(json.dumps(parsed_movies, indent=2, ensure_ascii=False), encoding="utf-8")

    indexed = index_tier2_knowledge_db(parsed_movies)
    main_cnt, lore_cnt = export_tier3_jsonl(parsed_movies)

    print(f"[Summary] Total scenes parsed: {total_scenes}")
    print(f"[Summary] Context distribution: {json.dumps(tag_counts)}")
    print(f"[Tier 2] Indexed {indexed} scenes into knowledge.db (table: mcu_film_dialogue)")
    print(f"[Tier 3] Exported {main_cnt} SFT conversations + {lore_cnt} adversarial-lore scene(s) to JSONL")


if __name__ == "__main__":
    run_pipeline()
