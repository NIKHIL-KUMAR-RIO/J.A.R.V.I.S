"""Test suite for Phase 4 Productivity Plugins."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

# Mock Player to test thread-safe UI callbacks without Qt widgets
class MockPlayer:
    def __init__(self):
        self.logs = []
        self.contents = []
        self.spoken = []
        self.quizzes = []

    def write_log(self, text: str):
        self.logs.append(text)

    def show_content(self, title: str, text: str):
        self.contents.append((title, text))

    def request_say(self, instruction: str):
        self.spoken.append(instruction)

    def show_quiz(self, topic: str, questions: list, grader=None):
        self.quizzes.append((topic, questions))

    def hide_quiz(self):
        self.quizzes.clear()


def test_pomodoro():
    print("Testing pomodoro.py...")
    from plugins import pomodoro
    player = MockPlayer()

    # 1. Start pomodoro
    res = pomodoro.run({"action": "start", "work_minutes": 25, "break_minutes": 5, "task": "Study Math"}, player=player)
    assert "Starting a 25-minute focus block" in res
    print("  ✓ Start pomodoro passed.")

    # 2. Check status
    res = pomodoro.run({"action": "status"}, player=player)
    assert "focus block" in res
    print("  ✓ Status check passed.")

    # 3. Stop pomodoro
    res = pomodoro.run({"action": "stop"}, player=player)
    assert "Pomodoro stopped" in res
    print("  ✓ Stop pomodoro passed.")

    # 4. Check stats
    res = pomodoro.run({"action": "stats"}, player=player)
    assert isinstance(res, str)
    print("  ✓ Stats check passed.")


def test_water_reminder():
    print("\nTesting water_reminder.py (Customized: 3000ml goal, 11:30 PM IST pacing)...")
    from plugins import water_reminder
    import tempfile
    player = MockPlayer()

    # Use isolated temp file to not delete real user state
    orig_file = water_reminder.STATE_FILE
    temp_dir = tempfile.mkdtemp()
    test_file = Path(temp_dir) / "test_water_state.json"
    water_reminder.STATE_FILE = test_file

    try:
        # 1. Startup check when unactivated -> must stay completely silent
        water_reminder.on_startup(player=player)
        assert len(player.spoken) == 0 and len(player.logs) == 0
        print("  ✓ Fresh unactivated on_startup stays silent.")

        # 2. Check status (activates hydration tracker)
        res = water_reminder.run({"action": "status"}, player=player)
        assert "3000" in res or "goal" in res.lower()
        print("  ✓ Default 3000ml goal status passed.")

        # 2b. Startup check once activated and asked_today=False -> prompts user
        import json as _json
        _st = _json.loads(test_file.read_text(encoding="utf-8"))
        _st["asked_today"] = False
        test_file.write_text(_json.dumps(_st), encoding="utf-8")
        water_reminder.on_startup(player=player)
        assert len(player.spoken) > 0
        print("  ✓ Activated on_startup inquiry passed.")

        # 3. Log drink (e.g. 500 ml)
        res = water_reminder.run({"action": "drink", "amount_ml": 500}, player=player)
        assert "Logged 500 ml" in res
        assert "500 of 3000 ml" in res
        assert "11:30 PM IST" in res
        print("  ✓ Drink logging and remaining calculation passed.")

        # 4. Start paced reminders
        res = water_reminder.run({"action": "start"}, player=player)
        assert "Water reminders started" in res
        assert "11:30 PM IST" in res
        print("  ✓ Start dynamically paced reminder passed.")

        # 5. Stop reminders
        res = water_reminder.run({"action": "stop"}, player=player)
        assert "Water reminders paused" in res
        print("  ✓ Stop reminders passed.")
    finally:
        water_reminder.STATE_FILE = orig_file
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_shopping_list():
    print("\nTesting shopping_list.py...")
    from plugins import shopping_list
    player = MockPlayer()

    # Reset shopping list state
    if shopping_list.STATE_FILE.exists():
        shopping_list.STATE_FILE.unlink()

    # 1. Add items
    res = shopping_list.run({"action": "add", "items": "oat milk, brown eggs, sourdough bread"}, player=player)
    assert "Added oat milk, brown eggs, sourdough bread" in res
    print("  ✓ Add items passed.")

    # 2. List items
    res = shopping_list.run({"action": "list"}, player=player)
    assert "3 items" in res
    print("  ✓ List items passed.")

    # 3. Check item off
    res = shopping_list.run({"action": "check", "items": "oat milk"}, player=player)
    assert "Checked off oat milk" in res
    print("  ✓ Check item passed.")

    # 4. Remove item
    res = shopping_list.run({"action": "remove", "items": "brown eggs"}, player=player)
    assert "Removed brown eggs" in res
    print("  ✓ Remove item passed.")

    # 5. Clear all
    res = shopping_list.run({"action": "clear", "which": "all"}, player=player)
    assert "empty" in res.lower()
    print("  ✓ Clear items passed.")


def test_quiz():
    print("\nTesting quiz.py...")
    from plugins import quiz
    player = MockPlayer()

    sample_questions = [
        {
            "type": "multiple_choice",
            "question": "What is the capital of France?",
            "options": ["London", "Paris", "Berlin"],
            "answer": "Paris",
            "note": "Paris has been the capital of France since 508 AD."
        },
        {
            "type": "true_false",
            "question": "The sun is a star.",
            "options": ["True", "False"],
            "answer": "True",
            "note": "The sun is a G-type main-sequence star."
        }
    ]

    # 1. Grade checks
    assert quiz.grade(sample_questions[0], "Paris") is True
    assert quiz.grade(sample_questions[0], "London") is False
    assert quiz.grade(sample_questions[1], "True") is True
    print("  ✓ Grading logic passed.")

    # 2. Start quiz
    res = quiz.run({"action": "start", "topic": "General Trivia", "questions": sample_questions}, player=player)
    assert "question" in res
    assert len(player.quizzes) == 1
    print("  ✓ Show quiz on HUD passed.")

    # 3. Stop quiz
    res = quiz.run({"action": "stop"}, player=player)
    assert "Quiz cleared" in res
    assert len(player.quizzes) == 0
    print("  ✓ Clear quiz passed.")


def test_calorie_counter():
    print("\nTesting calorie_counter.py schema and entry point...")
    from plugins import calorie_counter
    assert calorie_counter.PLUGIN["name"] == "calorie_counter"
    assert "query" in calorie_counter.PLUGIN["parameters"]["properties"]
    print("  ✓ Calorie counter schema valid.")


def run_all():
    test_pomodoro()
    test_water_reminder()
    test_shopping_list()
    test_quiz()
    test_calorie_counter()
    print("\n" + "=" * 50)
    print("ALL PHASE 4 PRODUCTIVITY SUITE TESTS PASSED!")
    print("=" * 50)


if __name__ == "__main__":
    run_all()
