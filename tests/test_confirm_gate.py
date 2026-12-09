"""Unit tests for code-enforced separate-message confirmation and open_folder (temp dir only)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions.file_controller import file_controller
from core import confirm
from plugins import gmail_control


class TestConfirmationGate(unittest.TestCase):
    def setUp(self):
        confirm.reset_message_confirmations()

    def tearDown(self):
        confirm.reset_message_confirmations()

    def test_delete_blocked_until_separate_yes_and_respects_no(self):
        with tempfile.TemporaryDirectory() as td:
            f_yes = Path(td) / "alpha.txt"
            f_no = Path(td) / "beta.txt"
            f_yes.write_text("alpha", encoding="utf-8")
            f_no.write_text("beta", encoding="utf-8")

            # Turn 1: user asks to delete alpha.txt -> must be BLOCKED even with forged confirmed param
            confirm.on_user_message(f"Delete {f_yes}")
            r1 = file_controller({"action": "delete", "path": str(f_yes), "confirmed": "yes"})
            self.assertIn("[CONFIRMATION_REQUIRED]", r1)
            self.assertTrue(f_yes.exists(), "File must still exist after initial delete attempt")

            # Same-turn retry by model must STILL be blocked
            r1_retry = file_controller({"action": "delete", "path": str(f_yes), "confirmed": True})
            self.assertIn("[CONFIRMATION_REQUIRED]", r1_retry)
            self.assertTrue(f_yes.exists())

            # Turn 2: user replies "yes" -> allowed once (even if model passes both full path and name)
            confirm.on_user_message("yes")
            r2 = file_controller({"action": "delete", "path": str(f_yes), "name": f_yes.name})
            self.assertIn("Moved to Trash", r2)
            self.assertFalse(f_yes.exists(), "Confirmed file should be moved to Recycle Bin")

            # Turn 3: user asks to delete beta.txt -> blocked
            confirm.on_user_message(f"Delete {f_no}")
            r3 = file_controller({"action": "delete", "path": str(f_no)})
            self.assertIn("[CONFIRMATION_REQUIRED]", r3)
            self.assertTrue(f_no.exists())

            # Turn 4: user replies "no" -> cancelled and blocked even if model tries calling delete
            confirm.on_user_message("no")
            r4 = file_controller({"action": "delete", "path": str(f_no)})
            self.assertIn("[CONFIRMATION_CANCELLED]", r4)
            self.assertTrue(f_no.exists(), "Declined file must remain untouched")

    def test_gmail_send_always_blocked_even_if_setting_false(self):
        with patch.object(
            gmail_control,
            "_load_settings",
            return_value={
                "auth_mode": "app_password",
                "email_address": "sender@example.com",
                "app_password": "secret",
                "oauth_credentials_path": "",
                "confirm_before_send": False,
            },
        ), patch.object(gmail_control, "_imap_send_message") as mock_send:
            confirm.on_user_message("Send email to alice@example.com")
            res = gmail_control.run(
                {
                    "action": "send",
                    "to": "alice@example.com",
                    "subject": "Test",
                    "body": "Hello",
                    "confirmed": True,
                }
            )
            self.assertIn("[CONFIRMATION_REQUIRED]", res)
            mock_send.assert_not_called()

            # Confirm in separate message -> now allowed
            confirm.on_user_message("yes")
            res2 = gmail_control.run(
                {
                    "action": "send",
                    "to": "alice@example.com",
                    "subject": "Test",
                    "body": "Hello",
                }
            )
            self.assertIn("status=done", res2)
            mock_send.assert_called_once()

    def test_git_push_and_payment_blocked_by_central_gate(self):
        confirm.on_user_message("Push to main and pay 50 dollars")
        g1 = confirm.gate_tool_call("dev_agent", {"command": "git push origin main"})
        self.assertIn("[CONFIRMATION_REQUIRED]", g1)

        confirm.on_user_message("yes")
        self.assertIsNone(confirm.gate_tool_call("dev_agent", {"command": "git push origin main"}))

        confirm.on_user_message("Buy the domain")
        p1 = confirm.gate_tool_call("shop_assistant", {"action": "checkout", "amount": "$50"})
        self.assertIn("[CONFIRMATION_REQUIRED]", p1)

        confirm.on_user_message("no")
        p2 = confirm.gate_tool_call("shop_assistant", {"action": "checkout", "amount": "$50"})
        self.assertIn("[CONFIRMATION_CANCELLED]", p2)

    def test_open_folder_on_temp_directory(self):
        with tempfile.TemporaryDirectory() as td:
            with patch("actions.file_controller.os.startfile") as mock_open:
                res = file_controller({"action": "open_folder", "path": td})
                self.assertIn("Opened folder in File Explorer", res)
                mock_open.assert_called_once_with(str(Path(td).resolve()))

    def test_category_scoped_confirmation_when_model_asks_in_text_first(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "gamma.txt"
            f.write_text("gamma", encoding="utf-8")

            # Turn 1: user asks to delete, model asks in text without calling tool
            confirm.on_user_message(f"Delete {f}")
            # Turn 2: user says yes -> delete allowed once, unrelated git_push still blocked!
            confirm.on_user_message("yes")
            self.assertIn(
                "[CONFIRMATION_REQUIRED]",
                confirm.gate_tool_call("dev_agent", {"command": "git push origin main"}),
            )
            res = file_controller({"action": "delete", "path": str(f)})
            self.assertIn("Moved to Trash", res)
            self.assertFalse(f.exists())

    def test_cross_channel_confirmation_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "cross.txt"
            f.write_text("cross", encoding="utf-8")

            confirm.on_user_message(f"Delete {f}", channel="desktop")
            r1 = file_controller({"action": "delete", "path": str(f)})
            self.assertIn("[CONFIRMATION_REQUIRED]", r1)

            # A "yes" from another channel (voice/web/telegram) must NOT confirm desktop's pending delete
            confirm.on_user_message("yes", channel="voice")
            with confirm.channel_scope("desktop"):
                r2 = file_controller({"action": "delete", "path": str(f)})
            self.assertIn("[CONFIRMATION_REQUIRED]", r2)
            self.assertTrue(f.exists())

            # Same-channel "yes" succeeds
            confirm.on_user_message("yes", channel="desktop")
            r3 = file_controller({"action": "delete", "path": str(f)})
            self.assertIn("Moved to Trash", r3)
            self.assertFalse(f.exists())

    def test_file_controller_blocks_protected_config_and_overwrite(self):
        cfg_target = Path(__file__).resolve().parent.parent / "config" / "api_keys.json"
        r_cfg = file_controller({"action": "read", "path": str(cfg_target)})
        self.assertIn("Access denied", r_cfg)

        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "existing.txt"
            f.write_text("original", encoding="utf-8")

            confirm.on_user_message(f"Overwrite {f}")
            r1 = file_controller({"action": "write", "path": str(f), "content": "new"})
            self.assertIn("[CONFIRMATION_REQUIRED]", r1)
            self.assertEqual(f.read_text(encoding="utf-8"), "original")

            confirm.on_user_message("yes")
            r2 = file_controller({"action": "write", "path": str(f), "content": "new"})
            self.assertIn("Written to", r2)
            self.assertEqual(f.read_text(encoding="utf-8"), "new")

    def test_code_helper_sandbox_and_run_gate(self):
        from actions.code_helper import code_helper

        cfg_target = Path(__file__).resolve().parent.parent / "config" / "api_keys.json"
        r_cfg = code_helper({"action": "explain", "file_path": str(cfg_target)})
        self.assertIn("Access denied", r_cfg)

        with tempfile.TemporaryDirectory() as td:
            script = Path(td) / "hello.py"
            script.write_text("print('hi-phase1')", encoding="utf-8")

            confirm.on_user_message(f"Run {script}")
            r1 = code_helper({"action": "run", "file_path": str(script)})
            self.assertIn("[CONFIRMATION_REQUIRED]", r1)

            confirm.on_user_message("yes")
            r2 = code_helper({"action": "run", "file_path": str(script)})
            self.assertIn("hi-phase1", r2)

    def test_tool_swarm_blocks_sensitive_subtasks(self):
        from core.tool_swarm import execute_single_tool

        res = execute_single_tool({"tool": "code_helper", "parameters": {"action": "run"}})
        self.assertFalse(res["success"])
        self.assertIn("Blocked", res["result"])

        res_del = execute_single_tool({"tool": "file_controller", "parameters": {"action": "delete"}})
        self.assertFalse(res_del["success"])
        self.assertIn("Blocked", res_del["result"])


if __name__ == "__main__":
    unittest.main()
