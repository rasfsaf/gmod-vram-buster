from __future__ import annotations

import io
import unittest

from gmod_vram_optimizer.console_ui import ConsoleUI


class InteractiveStringIO(io.StringIO):
    def isatty(self) -> bool:
        return True


class ConsoleUITests(unittest.TestCase):
    def test_banner_contains_product_and_studio_branding(self) -> None:
        stream = io.StringIO()

        ConsoleUI(stream=stream).banner()

        output = stream.getvalue()
        self.assertIn("GMod VRAM Buster", output)
        self.assertIn("Сделано 20IQ силами The One-Person Tech Studio", output)
        self.assertNotIn("\x1b[", output)
        box_lines = output.splitlines()[:3]
        self.assertEqual(len({len(line) for line in box_lines}), 1)

    def test_progress_renders_percentage_and_green_bar_content(self) -> None:
        stream = io.StringIO()

        ConsoleUI(stream=stream, width=10).progress(50, "Конвертация", "5/10")

        output = stream.getvalue()
        self.assertIn("[█████░░░░░]", output)
        self.assertIn("50.00%", output)
        self.assertIn("Конвертация — 5/10", output)

    def test_progress_clamps_values_and_throttles_redirected_output(self) -> None:
        low_stream = io.StringIO()
        low_ui = ConsoleUI(stream=low_stream, width=4)
        low_ui.progress(-10, "Старт")
        low_ui.progress(5, "Старт", "повтор в том же диапазоне")
        self.assertEqual(len(low_stream.getvalue().splitlines()), 1)
        self.assertIn("0.00%", low_stream.getvalue())

        high_stream = io.StringIO()
        ConsoleUI(stream=high_stream, width=4).progress(110, "Готово")
        self.assertIn("[████] 100.00%", high_stream.getvalue())

    def test_redirected_output_prints_stage_change_without_waiting_for_next_ten_percent(self) -> None:
        stream = io.StringIO()
        ui = ConsoleUI(stream=stream)

        ui.progress(20, "Зависимости", "установлены")
        ui.progress(22, "Установка", "копирование файлов")

        self.assertEqual(len(stream.getvalue().splitlines()), 2)
        self.assertIn("Установка", stream.getvalue())

    def test_wait_for_close_requires_any_key_only_in_interactive_console(self) -> None:
        output = InteractiveStringIO()
        input_stream = InteractiveStringIO("\n")

        ConsoleUI(stream=output, input_stream=input_stream).wait_for_close()

        self.assertIn("Нажмите любую клавишу, чтобы выйти", output.getvalue())

        redirected = io.StringIO()
        ConsoleUI(stream=redirected, input_stream=InteractiveStringIO("\n")).wait_for_close()
        self.assertEqual(redirected.getvalue(), "")

    def test_long_error_is_wrapped_instead_of_disappearing_to_the_right(self) -> None:
        output = io.StringIO()
        errors = io.StringIO()

        ConsoleUI(stream=output, error_stream=errors).error("ОШИБКА: " + "x" * 220)

        lines = errors.getvalue().splitlines()
        self.assertGreater(len(lines), 2)
        self.assertTrue(all(len(line) <= 100 for line in lines))


if __name__ == "__main__":
    unittest.main()
