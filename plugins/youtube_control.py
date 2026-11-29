"""
JARVIS plugin — YouTube Controller (Search, Playback, and Transcript Summarizer).

Unifies zero-token playback control, video search/play, and AI transcript
summarization into one seamless plugin.
"""

import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

PLUGIN = {
    "name": "youtube_control",
    "description": (
        "Controls YouTube playback, searches and plays videos, and summarizes video "
        "transcripts. Use for: 'pause the video', 'resume youtube', 'skip forward 30 seconds', "
        "'rewind 10 seconds', 'skip ad', 'mute youtube', 'volume up', 'volume down', "
        "'speed up video', 'go fullscreen', 'theater mode', 'restart the video', "
        "'play iron man trailer on youtube', 'search youtube for quantum physics', "
        "'summarize this youtube video', 'summarize video transcript'. "
        "Set 'action' to: 'play_pause', 'pause', 'resume', 'skip_ad', 'forward', "
        "'rewind', 'volume_up', 'volume_down', 'speed_up', 'speed_down', 'fullscreen', "
        "'theater_mode', 'miniplayer', 'restart', 'seek', 'captions', 'mute', "
        "'search', 'play', or 'summarize'. Pass the query or video URL in 'query'."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": (
                    "The action to perform: 'pause', 'resume', 'play_pause', 'captions', "
                    "'next', 'previous', 'forward', 'rewind', 'skip_ad', 'mute', 'volume_up', "
                    "'volume_down', 'speed_up', 'speed_down', 'fullscreen', 'theater_mode', "
                    "'miniplayer', 'restart', 'seek', 'search', 'play', or 'summarize'."
                ),
            },
            "query": {
                "type": "STRING",
                "description": "Search query or video URL for 'search', 'play', or 'summarize'.",
            },
            "seconds": {
                "type": "INTEGER",
                "description": "Number of seconds to jump forward or rewind (e.g. 5, 10, 15, 30). Defaults to 10.",
            },
            "percent": {
                "type": "INTEGER",
                "description": "Percentage of video to jump to (0 to 90). Used when action is 'seek'.",
            },
            "steps": {
                "type": "INTEGER",
                "description": "Number of increments for volume or speed adjustments.",
            },
        },
        "required": ["action"],
    },
}

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

_ACTION_ALIASES = {
    "pause": "pause",
    "resume": "resume",
    "unpause": "resume",
    "toggle_play": "play_pause",
    "play_pause": "play_pause",
    "captions": "captions",
    "subtitles": "captions",
    "next": "next",
    "next_video": "next",
    "prev": "previous",
    "previous": "previous",
    "forward": "forward",
    "fast_forward": "forward",
    "skip_forward": "forward",
    "rewind": "rewind",
    "backward": "rewind",
    "back": "rewind",
    "skip_ad": "skip_ad",
    "skip_ads": "skip_ad",
    "skip_advertisement": "skip_ad",
    "mute": "mute",
    "unmute": "mute",
    "volume_up": "volume_up",
    "louder": "volume_up",
    "volume_down": "volume_down",
    "quieter": "volume_down",
    "speed_up": "speed_up",
    "faster": "speed_up",
    "speed_down": "speed_down",
    "slower": "speed_down",
    "fullscreen": "fullscreen",
    "theater": "theater_mode",
    "theater_mode": "theater_mode",
    "miniplayer": "miniplayer",
    "restart": "restart",
    "beginning": "restart",
    "seek": "seek",
    "jump": "seek",
    "search": "search",
    "find": "search",
    "play": "play",
    "watch": "play",
    "summarize": "summarize",
    "summary": "summarize",
    "transcript": "summarize",
}


def _ensure_dpi_aware() -> None:
    try:
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _find_youtube_window():
    try:
        import pygetwindow as gw
    except ImportError:
        return None, "I need pygetwindow to find YouTube. Run: pip install pygetwindow"

    try:
        windows = gw.getAllWindows()
    except Exception as e:
        return None, f"Couldn't enumerate active windows: {e}"

    for w in windows:
        title = (w.title or "").lower()
        if "youtube" in title and not w.isMinimized:
            return w, ""

    for w in windows:
        title = (w.title or "").lower()
        if "youtube" in title:
            return w, ""

    return None, "Sir, I couldn't find an open YouTube window or tab."


def _focus_window(win) -> Optional[str]:
    try:
        if win.isMinimized:
            win.restore()
            time.sleep(0.1)
        win.activate()
        time.sleep(0.15)
        return None
    except Exception as e:
        return f"Couldn't bring YouTube to the foreground: {e}"


def _calculate_seeks(seconds: int, forward: bool = True):
    if seconds <= 0:
        seconds = 10
    tens = seconds // 10
    rem = seconds % 10
    fives = 1 if rem >= 3 else 0

    key_ten = "l" if forward else "j"
    key_five = "right" if forward else "left"

    actions = [key_ten] * tens + [key_five] * fives
    return actions if actions else [key_ten]


def _try_click_skip_ad_uia(win) -> bool:
    try:
        from pywinauto import Desktop
        uia_win = Desktop(backend="uia").window(handle=win._hWnd)
        if not uia_win.exists(timeout=0.5):
            return False

        skip_keywords = ("skip ad", "skip ads", "skip", "atla")
        for btn in uia_win.descendants(control_type="Button"):
            try:
                name = (btn.window_text() or "").strip().lower()
            except Exception:
                continue
            if any(k in name for k in skip_keywords):
                rect = btn.rectangle()
                if rect.width() > 0 and rect.height() > 0:
                    btn.click_input()
                    return True
    except Exception:
        pass
    return False


def _skip_ad(win) -> str:
    import pyautogui
    if _try_click_skip_ad_uia(win):
        return "Skipped the advertisement."

    try:
        pyautogui.press("tab")
        time.sleep(0.08)
        pyautogui.press("enter")
        return "Attempted to skip the ad via player controls."
    except Exception as e:
        return f"Failed to press skip shortcut: {e}"


def _scrape_first_video_url(query: str) -> Optional[str]:
    import requests
    search_url = f"https://www.youtube.com/results?search_query={quote_plus(query)}&sp=EgIQAQ%3D%3D"
    try:
        r = requests.get(search_url, headers=_HEADERS, timeout=10)
        video_ids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', r.text)
        seen = set()
        for vid in video_ids:
            if vid in seen or f"/shorts/{vid}" in r.text:
                continue
            return f"https://www.youtube.com/watch?v={vid}"
    except Exception as e:
        print(f"[YouTube] Search error: {e}")
    return None


def _extract_video_id(text: str) -> Optional[str]:
    match = re.search(r"(?:v=|\/v\/|youtu\.be\/|\/embed\/|\/shorts\/)([A-Za-z0-9_-]{11})", text or "")
    if match:
        return match.group(1)
    if re.match(r"^[A-Za-z0-9_-]{11}$", (text or "").strip()):
        return (text or "").strip()
    return None


def _get_transcript(video_id: str) -> Optional[str]:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
        transcript = None
        lang_priority = ["en", "hi", "es", "tr", "fr", "de"]

        try:
            transcript = transcript_list.find_manually_created_transcript(lang_priority)
        except Exception:
            pass

        if transcript is None:
            try:
                transcript = transcript_list.find_generated_transcript(lang_priority)
            except Exception:
                for t in transcript_list:
                    transcript = t
                    break

        if transcript is None:
            return None

        fetched = transcript.fetch()
        return " ".join(entry.get("text", "") for entry in fetched)
    except Exception as e:
        print(f"[YouTube] Transcript error: {e}")
        return None


def _handle_summarize(query: str, player=None) -> str:
    from core import gemini

    vid_id = _extract_video_id(query)
    video_url = ""
    if vid_id:
        video_url = f"https://www.youtube.com/watch?v={vid_id}"
    elif query:
        # User passed a title or search term -> find top video
        video_url = _scrape_first_video_url(query)
        if video_url:
            vid_id = _extract_video_id(video_url)

    if not vid_id:
        win, _ = _find_youtube_window()
        if win:
            title = win.title or ""
            video_url = _scrape_first_video_url(title.replace("- YouTube", "").strip())
            if video_url:
                vid_id = _extract_video_id(video_url)

    if not vid_id:
        return "Please specify which video to summarize (or provide a YouTube URL)."

    transcript = _get_transcript(vid_id)
    if not transcript:
        return "I couldn't retrieve a transcript for that video, sir. It may not have captions enabled."

    prompt = (
        "You are JARVIS. Summarize this YouTube video transcript clearly and concisely.\n"
        "Provide a 1-sentence overview followed by 3-5 bulleted key insights.\n\n"
        f"TRANSCRIPT (excerpt):\n{transcript[:25000]}"
    )
    summary = gemini.text(prompt, tier=gemini.SMART)
    if not summary:
        return "I was unable to summarize the transcript with Gemini, sir."

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    summary_path = desktop / f"youtube_summary_{ts}.txt"

    file_content = (
        f"JARVIS — YouTube Video Summary\n"
        f"{'─' * 50}\n"
        f"Video : {video_url or vid_id}\n"
        f"Date  : {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        f"{'─' * 50}\n\n"
        f"{summary}\n"
    )
    summary_path.write_text(file_content, encoding="utf-8")

    try:
        subprocess.Popen(["notepad.exe", str(summary_path)])
    except Exception:
        pass

    if player:
        try:
            player.write_log(f"JARVIS: YouTube transcript summarized -> {summary_path.name}")
            player.show_content("📺 YOUTUBE SUMMARY", summary)
        except Exception:
            pass

    return f"Here is the summary of the video, sir. I've also saved it to your Desktop as {summary_path.name}."


def run(parameters: dict, player=None, session_memory=None) -> str:
    _ensure_dpi_aware()

    raw_action = (parameters.get("action") or "").strip().lower().replace("-", "_").replace(" ", "_")
    query = (parameters.get("query") or "").strip()

    if not raw_action:
        if query:
            raw_action = "play"
        else:
            return "What would you like me to do with YouTube, sir?"

    action = _ACTION_ALIASES.get(raw_action, raw_action)

    # 1. Summarization
    if action == "summarize":
        return _handle_summarize(query, player=player)

    # 2. Search / Play new video
    if action in ("search", "play"):
        if not query:
            return "What video would you like me to search for, sir?"
        video_url = _scrape_first_video_url(query)
        if not video_url:
            video_url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
        subprocess.Popen(["cmd", "/c", "start", "", video_url], shell=False)
        if player:
            try:
                player.write_log(f"JARVIS: Playing YouTube video -> {query}")
            except Exception:
                pass
        return f"Playing {query} on YouTube."

    # 3. Active Window Playback Controls
    try:
        import pyautogui
    except ImportError:
        return "I need pyautogui for YouTube controls. Run: pip install pyautogui"

    win, err = _find_youtube_window()
    if not win:
        return err

    focus_err = _focus_window(win)
    if focus_err:
        return focus_err

    result_text = ""
    try:
        if action in ("pause", "resume", "play_pause"):
            pyautogui.press("k")
            result_text = "Paused the video." if action == "pause" else ("Resumed playback." if action == "resume" else "Toggled playback.")

        elif action == "captions":
            pyautogui.press("c")
            result_text = "Toggled captions."

        elif action == "next":
            pyautogui.hotkey("shift", "n")
            result_text = "Skipped to the next video."

        elif action == "previous":
            pyautogui.hotkey("shift", "p")
            result_text = "Returned to the previous video."

        elif action == "forward":
            sec = parameters.get("seconds") or 10
            for k in _calculate_seeks(sec, forward=True):
                pyautogui.press(k)
                time.sleep(0.05)
            result_text = f"Fast forwarded {sec} seconds."

        elif action == "rewind":
            sec = parameters.get("seconds") or 10
            for k in _calculate_seeks(sec, forward=False):
                pyautogui.press(k)
                time.sleep(0.05)
            result_text = f"Rewound {sec} seconds."

        elif action == "skip_ad":
            result_text = _skip_ad(win)

        elif action == "mute":
            pyautogui.press("m")
            result_text = "Toggled mute."

        elif action == "volume_up":
            steps = max(1, parameters.get("steps") or 2)
            for _ in range(steps):
                pyautogui.press("up")
                time.sleep(0.04)
            result_text = "Increased the volume."

        elif action == "volume_down":
            steps = max(1, parameters.get("steps") or 2)
            for _ in range(steps):
                pyautogui.press("down")
                time.sleep(0.04)
            result_text = "Decreased the volume."

        elif action == "speed_up":
            steps = max(1, parameters.get("steps") or 1)
            for _ in range(steps):
                pyautogui.hotkey("shift", ".")
                time.sleep(0.05)
            result_text = "Increased playback speed."

        elif action == "speed_down":
            steps = max(1, parameters.get("steps") or 1)
            for _ in range(steps):
                pyautogui.hotkey("shift", ",")
                time.sleep(0.05)
            result_text = "Decreased playback speed."

        elif action == "fullscreen":
            pyautogui.press("f")
            result_text = "Toggled fullscreen."

        elif action == "theater_mode":
            pyautogui.press("t")
            result_text = "Toggled theater mode."

        elif action == "miniplayer":
            pyautogui.press("i")
            result_text = "Toggled miniplayer."

        elif action == "restart":
            pyautogui.press("0")
            result_text = "Restarted the video from the beginning."

        elif action == "seek":
            pct = parameters.get("percent", 0)
            digit = str(int(round(min(90, max(0, int(pct))) / 10.0)))
            pyautogui.press(digit)
            result_text = f"Jumped to {int(digit) * 10}% of the video."

        else:
            return f"Sir, I don't recognize the YouTube action '{raw_action}'."

    except Exception as e:
        return f"Failed to execute YouTube action: {e}"

    if player:
        try:
            player.write_log(f"JARVIS: {result_text}")
            player.show_content("▶️ YOUTUBE", result_text)
        except Exception:
            pass

    return result_text
