from __future__ import annotations

import ctypes
import os
import sys
import textwrap
from dataclasses import dataclass, field
from typing import TextIO

from .product import PRODUCT_NAME, VERSION

GREEN = "\x1b[92m"
CYAN = "\x1b[96m"
DIM = "\x1b[2m"
RESET = "\x1b[0m"


def _enable_windows_vt(stream: TextIO) -> bool:
    if os.name != "nt" or not getattr(stream, "isatty", lambda: False)():
        return False


def _windows_console_attached() -> bool:
    if os.name != "nt" or sys.stdin is None or sys.stdout is None:
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        input_handle = kernel32.GetStdHandle(-10)
        output_handle = kernel32.GetStdHandle(-11)
        input_mode = ctypes.c_uint32()
        output_mode = ctypes.c_uint32()
        return bool(
            input_handle not in (0, -1)
            and output_handle not in (0, -1)
            and kernel32.GetConsoleMode(input_handle, ctypes.byref(input_mode))
            and kernel32.GetConsoleMode(output_handle, ctypes.byref(output_mode))
        )
    except (AttributeError, OSError):
        return False
    try:
        handle_id = -11 if stream is sys.stdout else -12
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(handle_id)
        mode = ctypes.c_uint32()
        if handle in (0, -1) or not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except (AttributeError, OSError):
        return False


@dataclass
class ConsoleUI:
    stream: TextIO = field(default_factory=lambda: sys.stdout)
    input_stream: TextIO = field(default_factory=lambda: sys.stdin)
    error_stream: TextIO = field(default_factory=lambda: sys.stderr)
    width: int = 38

    def __post_init__(self) -> None:
        self.interactive = bool(getattr(self.stream, "isatty", lambda: False)())
        self.input_interactive = bool(getattr(self.input_stream, "isatty", lambda: False)())
        self.color = _enable_windows_vt(self.stream) if self.interactive else False
        self._line_visible = False
        self._last_bucket = -1
        self._last_stage = ""

    def _paint(self, value: str, color: str) -> str:
        return f"{color}{value}{RESET}" if self.color else value

    def banner(self) -> None:
        title = f" {PRODUCT_NAME} v{VERSION} "
        subtitle = " Безопасная оптимизация текстур Garry's Mod для экономии VRAM "
        inner_width = max(62, len(title), len(subtitle))
        self.stream.write(self._paint(f"╔{title.ljust(inner_width, '═')}╗\n", CYAN))
        self.stream.write(f"║{subtitle.ljust(inner_width)}║\n")
        self.stream.write(self._paint(f"╚{'═' * inner_width}╝\n", CYAN))
        self.stream.write(self._paint("Сделано 20IQ силами The One-Person Tech Studio\n\n", DIM))
        self.stream.flush()

    def progress(self, percent: float, stage: str, detail: str = "") -> None:
        percent = max(0.0, min(100.0, percent))
        filled = min(self.width, round(self.width * percent / 100.0))
        bar = self._paint("█" * filled, GREEN) + "░" * (self.width - filled)
        label = f"[{bar}] {percent:6.2f}%  {stage}"
        if detail:
            label += f" — {detail}"
        if self.interactive:
            terminal_width = max(80, _console_width())
            clipped = label[: terminal_width - 1]
            self.stream.write("\r\x1b[2K" + clipped)
            self.stream.flush()
            self._line_visible = True
            return
        bucket = 100 if percent >= 100 else int(percent // 10) * 10
        if bucket > self._last_bucket or stage != self._last_stage:
            self._last_bucket = bucket
            self._last_stage = stage
            self.stream.write(label + "\n")
            self.stream.flush()

    def message(self, value: str = "") -> None:
        self.finish_line()
        self.stream.write(value + "\n")
        self.stream.flush()

    def error(self, value: str) -> None:
        self.finish_line()
        width = max(40, _console_width() - 2) if self.interactive else 100
        wrapped = textwrap.fill(
            value,
            width=width,
            break_long_words=True,
            break_on_hyphens=False,
            subsequent_indent="  ",
        )
        self.error_stream.write(wrapped + "\n")
        self.error_stream.flush()

    def finish_line(self) -> None:
        if self.interactive and self._line_visible:
            self.stream.write("\n")
            self.stream.flush()
            self._line_visible = False

    def wait_for_close(self) -> None:
        windows_console = (
            self.stream is sys.stdout
            and self.input_stream is sys.stdin
            and _windows_console_attached()
        )
        if not windows_console and (not self.interactive or not self.input_interactive):
            return
        self.finish_line()
        self.stream.write("\nНажмите любую клавишу, чтобы выйти...")
        self.stream.flush()
        try:
            if windows_console:
                import msvcrt
                msvcrt.getwch()
            else:
                self.input_stream.read(1)
        except (EOFError, OSError, KeyboardInterrupt):
            return


def _console_width() -> int:
    try:
        return os.get_terminal_size().columns
    except OSError:
        return 100
