"""Offline verification tests for the JARVIS MCU training pipeline."""

import importlib.util
import json
import sqlite3
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


class TestMCUTrainingPipeline(unittest.TestCase):
    def test_backups_exist_and_core_prompt_untouched(self):
        bak = BASE_DIR / "backup_pre_mcu"
        for rel in (
            "main.py",
            "core/persona_engine.py",
            "core/prompt.txt",
            "memory/knowledge.db",
            "memory/memory_manager.py",
        ):
            self.assertTrue((bak / rel).is_file(), f"Missing backup: {rel}")

        self.assertEqual(
            (BASE_DIR / "core" / "prompt.txt").read_bytes(),
            (bak / "core" / "prompt.txt").read_bytes(),
        )

    def test_other_personas_unchanged(self):
        import core.persona_engine as cur_pe

        spec = importlib.util.spec_from_file_location(
            "bak_pe", str(BASE_DIR / "backup_pre_mcu" / "core" / "persona_engine.py")
        )
        bak_pe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bak_pe)

        for pid in ("friday", "edith"):
            self.assertEqual(cur_pe.ARCHETYPES[pid], bak_pe.ARCHETYPES[pid])

        self.assertEqual(cur_pe.ARCHETYPES["friday"]["address"], "Boss")
        self.assertEqual(cur_pe.ARCHETYPES["ultron"]["address"], "")
        self.assertNotIn("Creator", cur_pe.ARCHETYPES["ultron"]["switch_ack"])

        jarvis_dir = cur_pe.ARCHETYPES["jarvis"]["system_directive"]
        self.assertIn("STRICT TRUTHFULNESS", jarvis_dir)
        self.assertIn("ACTION HONESTY", jarvis_dir)
        self.assertIn("URGENT PROBLEMS", jarvis_dir)
        self.assertIn("MOVIES VS USER", jarvis_dir)
        self.assertNotIn("72 degrees", jarvis_dir)
        self.assertNotIn("Belgian waffle", jarvis_dir)

    def test_parsed_scenes_and_tags_and_pepper_fix(self):
        all_parsed = json.loads(
            (BASE_DIR / "training" / "parsed" / "mcu_all_parsed.json").read_text(encoding="utf-8")
        )
        self.assertEqual(len(all_parsed), 5)
        total = sum(m["scene_count"] for m in all_parsed)
        self.assertEqual(total, 37)

        seen_tags = set()
        for movie in all_parsed:
            for sc in movie["scenes"]:
                seen_tags.add(sc["context"])
                blob = json.dumps(sc, ensure_ascii=False).lower()
                self.assertNotIn("wife", blob)
        self.assertEqual(
            seen_tags,
            {
                "[Garage Banter]",
                "[Flight Test]",
                "[System Diagnostics]",
                "[Combat / High Load]",
                "[Social / Gatekeeping]",
                "[Concern / Wellbeing]",
            },
        )

    def test_tier2_knowledge_db_isolation(self):
        from memory.memory_manager import DB_PATH, search_memory

        with sqlite3.connect(str(DB_PATH)) as conn:
            mcu_cnt = conn.execute("SELECT COUNT(*) FROM mcu_film_dialogue").fetchone()[0]
            doc_mcu_cnt = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE source = 'mcu_dialogue'"
            ).fetchone()[0]
        self.assertEqual(mcu_cnt, 37)
        self.assertEqual(doc_mcu_cnt, 0)

        for normal_q in ("college", "flight", "heart", "palladium", "sleep", "anxiety"):
            res = search_memory(normal_q)
            self.assertNotIn("[MCU FILM DIALOGUE", res)

        movie_res = search_memory("Iron Man 1 test flight")
        self.assertIn("[MCU FILM DIALOGUE", movie_res)
        self.assertIn("[FILM DIALOGUE | Iron Man (2008)", movie_res)

    def test_tier3_jsonl_export_only(self):
        ds_path = BASE_DIR / "training" / "dataset" / "jarvis_mcu_dataset.jsonl"
        lore_path = BASE_DIR / "training" / "dataset" / "jarvis_mcu_lore_only.jsonl"
        main_rows = [json.loads(line) for line in ds_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        lore_rows = [json.loads(line) for line in lore_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(main_rows), 36)
        self.assertEqual(len(lore_rows), 1)
        self.assertEqual(lore_rows[0]["interaction"], "adversarial_lore")


if __name__ == "__main__":
    unittest.main()
