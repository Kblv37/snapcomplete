import tempfile
import unittest
import struct
import sys
from unittest import mock
from pathlib import Path

from src.predictor import PrefixPredictor
from src.pause_state import PauseState
from src.config import DEFAULT_SETTINGS, AppConfig
from src.i18n import localized_choice_mapping, translate
from src.constants import asset_path, user_data_dir
from src.settings_gui import set_start_with_windows


class PredictorSmokeTests(unittest.TestCase):
    def make_predictor(self, directory):
        words = Path(directory) / "base.txt"
        words.write_text("as 10\nad 10\nwas 10\nsad 10\nда 10\nвы 10\nword 10\n", encoding="utf-8")
        return PrefixPredictor(words_path=words, data_dir=directory, flush_interval=3600)

    def test_movement_filter_words_and_ngrams(self):
        with tempfile.TemporaryDirectory() as directory:
            predictor = self.make_predictor(directory)
            for token in ("wasd", "wwaa", "цфыв", "фыввв", "www", "a"):
                predictor.learn_word(token, ("wasd", "wwaa"), accepted=True)
            for token in ("was", "sad", "да", "вы", "word"):
                predictor.learn_word(token, ("wasd", "wwaa"), accepted=True)
            predictor.flush()
            learned = {entry.casefold() for entry, _ in predictor.list_user_entries("words")}
            for token in ("wasd", "wwaa", "цфыв", "фыввв", "www", "a"):
                self.assertNotIn(token.casefold(), learned)
            for token in ("was", "sad", "да", "вы", "word"):
                self.assertIn(token.casefold(), learned)
            for filename in ("user_bigrams.txt", "user_trigrams.txt"):
                contents = Path(directory, filename).read_text(encoding="utf-8").casefold()
                for token in ("wasd", "wwaa", "цфыв", "фыввв", "www"):
                    self.assertNotIn(token, contents)
    def test_load_filter_delete_words_bigrams_trigrams(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "user_words.txt").write_text("alpha 4\nbeta 2\n", encoding="utf-8")
            Path(directory, "user_bigrams.txt").write_text("alpha beta 3\nalpha gamma 1\n", encoding="utf-8")
            Path(directory, "user_trigrams.txt").write_text("alpha beta gamma 5\nalpha beta delta 1\n", encoding="utf-8")
            predictor = self.make_predictor(directory)
            self.assertEqual(predictor.list_user_entries("words", "alp"), [("alpha", 4)])
            self.assertEqual(predictor.list_user_entries("bigrams", "beta"), [("alpha beta", 3)])
            self.assertEqual(predictor.list_user_entries("trigrams", "gamma"), [("alpha beta gamma", 5)])
            self.assertTrue(predictor.delete_user_word("alpha"))
            self.assertTrue(predictor.delete_user_bigram("alpha", "beta"))
            self.assertTrue(predictor.delete_user_trigram("alpha", "beta", "gamma"))
            self.assertNotIn("alpha", [entry for entry, _ in predictor.list_user_entries("words")])
            self.assertNotIn(("alpha beta", 3), predictor.list_user_entries("bigrams"))
            self.assertNotIn(("alpha beta gamma", 5), predictor.list_user_entries("trigrams"))

    def test_pause_state_notifies_all_views(self):
        state = PauseState()
        seen = []
        state.subscribe(seen.append)
        self.assertTrue(state.set(True))
        self.assertFalse(state.set(True))
        self.assertTrue(state.paused)
        self.assertFalse(state.toggle())
        self.assertEqual(seen, [True, False])

    def test_localized_choices_preserve_internal_config_values(self):
        for language in ("en", "ru", "uz"):
            display = localized_choice_mapping(language, "display")
            fallback = localized_choice_mapping(language, "fallback")
            self.assertEqual(display[translate(language, "display_full")], "full")
            self.assertEqual(display[translate(language, "display_suffix")], "suffix")
            self.assertEqual(fallback[translate(language, "position_bottom_right")], "bottom-right")
            self.assertEqual(fallback[translate(language, "position_top_left")], "top-left")
        with tempfile.TemporaryDirectory() as directory:
            config = AppConfig(Path(directory) / "config.json")
            config.update({"display_mode": display[translate("uz", "display_suffix")],
                           "fallback_corner": fallback[translate("uz", "position_bottom_right")]})
            saved = Path(directory, "config.json").read_text(encoding="utf-8")
            self.assertIn('"display_mode": "suffix"', saved)
            self.assertIn('"fallback_corner": "bottom-right"', saved)
        self.assertEqual(DEFAULT_SETTINGS["fallback_corner"], "bottom-right")

    def test_shared_icons_are_valid_multisize_icos(self):
        expected = {16, 32, 48, 256}
        for filename in ("snapcomplete.ico", "snapcomplete_paused.ico"):
            path = asset_path("assets", filename)
            self.assertTrue(path.is_file(), str(path))
            data = path.read_bytes()
            reserved, kind, count = struct.unpack_from("<HHH", data)
            self.assertEqual((reserved, kind, count), (0, 1, 4))
            sizes = set()
            for index in range(count):
                width, height, _, _, planes, bits, length, offset = struct.unpack_from(
                    "<BBBBHHII", data, 6 + index * 16)
                width = width or 256
                height = height or 256
                sizes.add(width)
                self.assertEqual(width, height)
                self.assertEqual((planes, bits), (1, 32))
                self.assertEqual(data[offset:offset + 8], b"\x89PNG\r\n\x1a\n")
                self.assertGreater(length, 64)
                self.assertEqual(struct.unpack_from(">II", data, offset + 16), (width, height))
            self.assertEqual(sizes, expected)

    def test_frozen_resources_and_portable_user_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / "bundle"
            (bundle / "data").mkdir(parents=True)
            (bundle / "data" / "en.txt").write_text("frozenword 80\n", encoding="utf-8")
            executable = root / "portable" / "snapcomplete.exe"
            executable.parent.mkdir()
            with (mock.patch.object(sys, "frozen", True, create=True),
                  mock.patch.object(sys, "_MEIPASS", str(bundle), create=True),
                  mock.patch.object(sys, "executable", str(executable))):
                self.assertEqual(asset_path("assets", "snapcomplete.ico"),
                                 bundle / "assets" / "snapcomplete.ico")
                self.assertEqual(asset_path("data", "config.example.json"),
                                 bundle / "data" / "config.example.json")
                self.assertEqual(user_data_dir(), executable.parent / "data")
                self.assertEqual(AppConfig().path, executable.parent / "data" / "config.json")
                predictor = PrefixPredictor()
                self.assertIn("frozenword", predictor.entries)
                self.assertEqual(predictor.user_path, executable.parent / "data" / "user_words.txt")

    def test_frozen_startup_shortcut_targets_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "snapcomplete-windows-arm64.exe"
            with (mock.patch.dict("os.environ", {"APPDATA": directory}),
                  mock.patch.object(sys, "frozen", True, create=True),
                  mock.patch.object(sys, "executable", str(executable)),
                  mock.patch("src.settings_gui.subprocess.run") as run):
                set_start_with_windows(True)
            command = run.call_args.args[0][-1]
            self.assertIn(str(executable), command)
            self.assertIn("$link.Arguments=''", command)
            self.assertNotIn("pythonw.exe", command)
            self.assertNotIn("main.py", command)


if __name__ == "__main__":
    unittest.main()
