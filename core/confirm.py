"""
core/confirm.py — a confirmation the model cannot forge.

THE PROBLEM WITH THE OLD GATE
    computer_settings guarded shutdown and restart like this:

        confirmed = str(params.get("confirmed", "")).lower()
        if confirmed not in ("yes", "true", "1", "confirm"):
            return "Please confirm by calling again with confirmed=yes."

    `confirmed` is a tool parameter, which means the *model* writes it. Nothing
    stops it from sending confirmed=yes on the first call, and nothing checks
    that a human was ever involved. It is a convention, not a gate — and its
    coverage was two actions, so deleting files and switching off the WiFi the
    assistant is talking over went through with no gate at all.

THE DESIGN HERE
    The confirmation token is issued by the *interface*, never by the model:

      1. An action calls `request(...)` with a callable that does the real work.
      2. This module hands the UI a banner with CONFIRM / CANCEL and returns
         IMMEDIATELY with a sentence for the model to say out loud.
      3. If — and only if — the user presses CONFIRM, the UI calls `resolve()`,
         which runs the stored callable off the Qt thread.

    Nothing blocks. The model keeps talking while the banner is up, so this
    costs no latency at all; in fact it is cheaper than the old gate, which
    burned two tool round trips (reject, then re-call) on every shutdown.

WHAT BELONGS HERE AND WHAT DOES NOT
    Only genuinely irreversible things. Anything that can be reversed should be
    done at once and pushed onto core/undo.py instead — undo is faster than a
    question, and an assistant that asks before every action is one nobody uses.
"""

from __future__ import annotations

import contextlib
import contextvars
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

# A pending confirmation is abandoned after this long. Chosen to outlast a
# normal "hang on, let me look at the screen" pause without leaving a live
# shutdown button sitting on the HUD for the rest of the day.
TIMEOUT_SECONDS = 90.0
TURN_TIMEOUT_SECONDS = 120.0

_INGRESS_CHANNEL: contextvars.ContextVar[str] = contextvars.ContextVar(
    "jarvis_confirm_channel", default=""
)


@contextlib.contextmanager
def channel_scope(channel: str):
    """Bind the active ingress channel ('desktop', 'voice', 'web', 'telegram') for this call."""
    token = _INGRESS_CHANNEL.set(str(channel or "default").strip().lower() or "default")
    try:
        yield
    finally:
        _INGRESS_CHANNEL.reset(token)


def resolve_channel(fallback: str = "default") -> str:
    """Return context-scoped channel if active, otherwise `fallback`."""
    return _INGRESS_CHANNEL.get() or fallback

_AFFIRMATIVE_RE = re.compile(
    r"^\s*(?:yes|yeah|yep|yup|sure|ok|okay|confirm|confirmed|approve|approved|"
    r"proceed|go\s+ahead|do\s+it|send\s+it|delete\s+it|push\s+it|pay\s+now|"
    r"yes\s+please|yes,?\s+(?:do\s+it|proceed|go\s+ahead|delete\s+it|send\s+it|push\s+it|confirm))\s*[.!]*\s*$",
    re.IGNORECASE,
)
_NEGATIVE_RE = re.compile(
    r"^\s*(?:no|nope|nah|cancel|stop|abort|never\s*mind|forget\s+it|"
    r"don'?t|do\s+not|no\s+thanks|no,?\s+(?:cancel|stop|don'?t|do\s+not))\s*[.!]*\s*$",
    re.IGNORECASE,
)


@dataclass
class _TurnPending:
    signature: str
    label: str
    created_turn: int
    expires_at: float
    created_channel: str = "default"


_turn_seq: int = 0
_turn_pending: Dict[str, _TurnPending] = {}
_authorized_sigs: set[str] = set()
_authorized_categories: set[str] = set()
_authorized_turn: int = -1
_authorized_channel: str = "default"
_active_channel: str = "default"
_prev_user_text: str = ""
_prev_user_channel: str = "default"
_cancelled_label: Optional[str] = None


def _infer_categories(text: str) -> set[str]:
    low = (text or "").lower()
    cats: set[str] = set()
    if re.search(r"\b(?:delete|remove|trash|erase|unlink)\b", low):
        cats.add("delete")
    if re.search(r"\b(?:email|mail|gmail|send)\b", low):
        cats.add("email_send")
    if re.search(r"\b(?:git\s+push|push)\b", low):
        cats.add("git_push")
    if re.search(r"\b(?:pay|payment|buy|purchase|checkout|order)\b", low):
        cats.add("payment")
    return cats


def on_user_message(text: str, channel: Optional[str] = None) -> None:
    """Record a genuine new user message BEFORE the model sees it, scoped by channel.

    Only real user-input ingress (typed command, voice transcript, Telegram/web
    message, or test harness user turn) may call this. Confirmations on one
    channel cannot authorize pending irreversible operations from a different channel.
    """
    global _turn_seq, _turn_pending, _authorized_sigs, _authorized_categories
    global _authorized_turn, _authorized_channel, _active_channel
    global _prev_user_text, _prev_user_channel, _cancelled_label

    msg = " ".join(str(text or "").split())
    ch = (channel or _INGRESS_CHANNEL.get() or "default").strip().lower() or "default"
    if ch == "internal":
        return

    now = time.monotonic()
    with _lock:
        _turn_seq += 1
        _active_channel = ch
        # Previous turn's single-use authorization expires immediately
        _authorized_sigs = set()
        _authorized_categories = set()
        _authorized_turn = -1
        _authorized_channel = ch
        _cancelled_label = None

        _turn_pending = {k: v for k, v in _turn_pending.items() if now <= v.expires_at}

        if msg and _AFFIRMATIVE_RE.match(msg):
            same_ch_pending = {
                sig: p for sig, p in _turn_pending.items()
                if p.created_turn < _turn_seq and p.created_channel == ch
            }
            if same_ch_pending:
                _authorized_sigs = set(same_ch_pending.keys())
                _authorized_turn = _turn_seq
                _authorized_channel = ch
            elif _turn_seq >= 2 and _prev_user_text and _prev_user_channel == ch:
                # Model asked in text on the previous turn without invoking the tool first
                _authorized_categories = _infer_categories(_prev_user_text)
                if _authorized_categories:
                    _authorized_turn = _turn_seq
                    _authorized_channel = ch
            _prev_user_text = ""
            _prev_user_channel = ch
        elif msg and _NEGATIVE_RE.match(msg):
            cancelled_items = [p for p in _turn_pending.values() if p.created_channel == ch]
            labels = [p.label for p in cancelled_items]
            _cancelled_label = "; ".join(labels) if labels else "requested action"
            _turn_pending = {
                k: v for k, v in _turn_pending.items() if v.created_channel != ch
            }
            _prev_user_text = ""
            _prev_user_channel = ch
        else:
            # An unrelated new request drops old unconfirmed actions for this channel
            _turn_pending = {
                k: v for k, v in _turn_pending.items() if v.created_channel != ch
            }
            _prev_user_text = msg
            _prev_user_channel = ch


def reset_message_confirmations() -> None:
    """Reset message-turn confirmation state (for new sessions or unit tests)."""
    global _turn_seq, _turn_pending, _authorized_sigs, _authorized_categories
    global _authorized_turn, _authorized_channel, _active_channel
    global _prev_user_text, _prev_user_channel, _cancelled_label
    with _lock:
        _turn_seq = 0
        _turn_pending.clear()
        _authorized_sigs = set()
        _authorized_categories = set()
        _authorized_turn = -1
        _authorized_channel = "default"
        _active_channel = "default"
        _prev_user_text = ""
        _prev_user_channel = "default"
        _cancelled_label = None


def require_message_confirmation(
    signature: str,
    label: str,
    channel: Optional[str] = None,
) -> Optional[str]:
    """Enforce separate-message user confirmation for irreversible actions.

    Returns None ONLY when the user explicitly confirmed this exact pending
    signature (or matching request category after a model confirmation question)
    in a separate message on the same channel.
    """
    global _turn_pending, _authorized_sigs, _authorized_categories, _authorized_turn, _cancelled_label

    now = time.monotonic()
    category = signature.split(":", 1)[0]
    ch = (channel or _INGRESS_CHANNEL.get() or _active_channel or "default").strip().lower() or "default"
    with _lock:
        _turn_pending = {k: v for k, v in _turn_pending.items() if now <= v.expires_at}
        pending = _turn_pending.get(signature)

        # Path A: Tool was blocked on an earlier turn and user confirmed this exact signature on same channel
        if (
            signature in _authorized_sigs
            and _authorized_turn == _turn_seq
            and _authorized_channel == ch
            and pending is not None
            and pending.created_turn < _turn_seq
            and pending.created_channel == ch
        ):
            _authorized_sigs.discard(signature)
            _turn_pending.pop(signature, None)
            _cancelled_label = None
            return None

        # Path B: Model asked in text on Turn 1 without calling the tool, then user replied "yes" on Turn 2 (same channel)
        if (
            _authorized_turn == _turn_seq
            and _authorized_channel == ch
            and category in _authorized_categories
        ):
            _authorized_categories.discard(category)
            _turn_pending.pop(signature, None)
            _cancelled_label = None
            return None

        if _cancelled_label:
            cancelled = _cancelled_label
            _cancelled_label = None
            return (
                f"[CONFIRMATION_CANCELLED] Cancelled: user declined '{cancelled}'. "
                f"Nothing was executed or modified."
            )

        _turn_pending[signature] = _TurnPending(
            signature=signature,
            label=label,
            created_turn=_turn_seq,
            expires_at=now + TURN_TIMEOUT_SECONDS,
            created_channel=ch,
        )

    _log(f"SYS: Blocked pending separate-message confirmation — {label}")
    return (
        f"[CONFIRMATION_REQUIRED] Blocked: '{label}' was NOT executed. "
        f"Ask the user to reply 'yes' or 'no' in a separate message (do not claim it is on screen)."
    )


def gate_tool_call(name: str, args: Dict[str, Any]) -> Optional[str]:
    """Central code-level gate for irreversible actions across all personas/models.

    Note: `file_controller` (`delete`) and `gmail_control` (`send`) enforce
    `require_message_confirmation` inside the tools themselves so direct calls
    are protected too. This central gate covers other tools for delete, email
    send, git push, and payment operations.
    """
    tool = str(name or "").strip().lower()
    a = args or {}
    act = str(a.get("action") or "").strip().lower()
    blob = " ".join(str(v) for v in a.values() if v is not None).lower()

    # Delete actions in other tools (e.g. calendar_control)
    if tool != "file_controller" and act in ("delete", "delete_event", "remove_event"):
        target = str(a.get("event_id") or a.get("title") or a.get("path") or a.get("name") or tool)
        return require_message_confirmation(f"delete:{tool}:{target}", f"delete {target} via {tool}")

    # Git push detection across dev/shell/typing tools
    if re.search(r"\bgit\s+push\b", blob):
        return require_message_confirmation(f"git_push:{tool}:{blob[:80]}", f"git push via {tool}")

    # Payment / purchase / checkout actions
    if (
        act in ("pay", "payment", "purchase", "checkout", "buy", "place_order", "confirm_order")
        or any(k in tool for k in ("payment", "checkout", "pay"))
        or (tool == "shop_assistant" and act in ("buy", "order", "checkout", "pay"))
    ):
        target = str(a.get("item") or a.get("amount") or a.get("merchant") or act or tool)
        return require_message_confirmation(f"payment:{tool}:{target}", f"payment ({target}) via {tool}")

    return None


@dataclass
class _Pending:
    key:     str
    title:   str
    detail:  str
    run:     Callable[[], str]
    at:      float
    # Plugins written for Torvis (the same file runs in both) pass these:
    # what to do with the result once it ran, and what to do when it is
    # cancelled, expires or cannot be asked - a caller waiting on the answer
    # (plugins/screen_agent) is released at once.
    report:    Optional[Callable[[str], None]] = None
    on_cancel: Optional[Callable[[], None]] = None


_pending: Optional[_Pending] = None
_lock = threading.Lock()

# Set once at startup by main.py. Signature: (title, detail) -> None for show,
# and () -> None for hide. Both are marshalled onto the Qt thread by the UI.
_show_cb: Optional[Callable[[str, str], None]] = None
_hide_cb: Optional[Callable[[], None]] = None
_log_cb:  Optional[Callable[[str], None]] = None


def bind(show, hide, log=None) -> None:
    """Wire this module to the HUD. Called once from main.py at startup."""
    global _show_cb, _hide_cb, _log_cb
    _show_cb, _hide_cb, _log_cb = show, hide, log


def _log(msg: str) -> None:
    if _log_cb:
        try:
            _log_cb(msg)
        except Exception:
            pass


def _call(fn, *args) -> None:
    if fn is None:
        return
    try:
        fn(*args)
    except Exception as e:
        print(f"[Confirm] callback failed: {type(e).__name__}: {e}")


def request(key: str, title: str, detail: str, run: Callable[[], str],
            report: Optional[Callable[[str], None]] = None,
            on_cancel: Optional[Callable[[], None]] = None,
            always: Optional[Callable[[], None]] = None,
            on_behalf: bool = False) -> str:
    """Park an irreversible action behind the on-screen gate.

    `report(result)` receives what `run` returned once it ran; `on_cancel()`
    is called when it is cancelled, expires or cannot be asked. `always` and
    `on_behalf` are accepted for plugins written for Torvis: here every such
    step is simply asked, as a plain confirmation.

    Returns the sentence the tool should hand back to the model — phrased as an
    instruction so the assistant asks the user out loud in their own language,
    rather than reading an English string verbatim."""
    global _pending

    if _show_cb is None:
        # No interface bound (headless, or a very early call). Refuse rather
        # than silently performing something irreversible.
        _call(on_cancel)
        return (f"I cannot confirm '{title}' right now because the interface is "
                f"not available, so I have not done it.")

    with _lock:
        _pending = _Pending(key=key, title=title, detail=detail,
                            run=run, at=time.monotonic(),
                            report=report, on_cancel=on_cancel)

    try:
        _show_cb(title, detail)
    except Exception as e:
        with _lock:
            _pending = None
        _call(on_cancel)
        return f"Could not ask for confirmation: {e}. Nothing was done."

    _log(f"SYS: Awaiting confirmation — {title}")
    return (
        f"[CONFIRMATION_PENDING] I have put a confirmation on screen for: {title}. "
        f"Say ONE short sentence in the user's own language telling them you need "
        f"them to confirm it on the HUD before you do it. Do not claim it is done."
    )


def resolve(accepted: bool) -> None:
    """Called by the UI when the user presses CONFIRM or CANCEL.

    Runs the stored callable on a worker thread — this is invoked from the Qt
    thread, and shutting the machine down from inside a button handler would
    freeze the interface on its way out."""
    global _pending

    with _lock:
        p, _pending = _pending, None

    if _hide_cb:
        try:
            _hide_cb()
        except Exception:
            pass

    if p is None:
        return

    if time.monotonic() - p.at > TIMEOUT_SECONDS:
        _log(f"SYS: Confirmation expired — {p.title}")
        _call(p.on_cancel)
        return

    if not accepted:
        _log(f"SYS: Cancelled — {p.title}")
        _call(p.on_cancel)
        return

    def _worker():
        try:
            result = p.run() or "Done."
            _log(f"SYS: Confirmed — {p.title}. {result}")
        except Exception as e:
            result = f"It failed: {e}"
            _log(f"ERR: {p.title} failed — {e}")
        _call(p.report, str(result))

    threading.Thread(target=_worker, daemon=True,
                     name=f"confirm-{p.key}").start()


def pending_title() -> str:
    """'' when nothing is waiting. Lets an action avoid stacking two banners."""
    with _lock:
        if _pending is None:
            return ""
        if time.monotonic() - _pending.at > TIMEOUT_SECONDS:
            return ""
        return _pending.title


def withdraw(key: str) -> bool:
    """Take a waiting question of this `key` off the screen without running
    it (its asker stopped). True when there was one."""
    global _pending
    with _lock:
        if _pending is None or _pending.key != key:
            return False
        _pending = None
    if _hide_cb:
        try:
            _hide_cb()
        except Exception:
            pass
    return True


def pending_since() -> Optional[float]:
    """When (time.monotonic) the waiting question was put on screen, or None.
    An answer that is not a press - a gesture - must have begun after it."""
    with _lock:
        if _pending is None or time.monotonic() - _pending.at > TIMEOUT_SECONDS:
            return None
        return _pending.at
