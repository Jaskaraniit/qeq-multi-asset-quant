"""Writing files that are complete or absent, and never replaced (P2-I06; P2-D09).

A file is written under a temporary name, flushed to the disk, and then given its final
name in one step that fails if the name is taken. A crash leaves the final name absent or
the file complete. Paths are built only from checked parts, never from a provider's text.
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from hashlib import sha256
from pathlib import Path
from typing import Final

from qeq.core.errors import StorageError

__all__ = [
    "MAX_PATH",
    "Step",
    "build_path",
    "no_step",
    "patiently",
    "publish",
    "remove",
    "sync_folder",
    "temporary",
    "write_new",
]

#: Called with a name before and after each critical step; the fault tests stop there.
type Step = Callable[[str], None]

#: Seconds between tries when Windows refuses a file: at most about two seconds in all.
WAITS: Final = (0.01, 0.05, 0.1, 0.2, 0.5, 1.0) if os.name == "nt" else ()

#: The classic limit of Windows, applied on every platform so that a store can be moved.
MAX_PATH: Final = 259

_PART: Final = re.compile(r"[a-z0-9][a-z0-9._=-]{0,127}", re.ASCII)
_RESERVED: Final = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", re.ASCII)


def no_step(name: str) -> None:
    """The default :data:`Step`: does nothing."""


def build_path(root: Path, *parts: str) -> Path:
    """``root`` joined with checked parts: lowercase names without separators, ``..``,
    trailing dots or names that Windows reserves. The length is checked too."""
    for part in parts:
        if not _PART.fullmatch(part) or part.endswith(".") or _RESERVED.fullmatch(part):
            raise StorageError(
                f"{part!r} cannot be part of a path", details={"reason": "unsafe_path"}
            )
    path = root.joinpath(*parts)
    if len(str(path.absolute())) > MAX_PATH:
        raise StorageError(
            f"the path is longer than {MAX_PATH} characters; use a shorter data folder",
            details={"reason": "path_too_long"},
        )
    return path


def patiently[T](action: Callable[[], T]) -> T:
    """Do ``action``, and on Windows do it again after a short wait if it is refused.

    There a new file cannot be renamed or deleted while another program, usually a virus
    scanner, has it open. That lasts milliseconds. A refusal that lasts is raised."""
    for wait in WAITS:
        try:
            return action()
        except PermissionError:
            time.sleep(wait)
    return action()


def temporary(final: Path) -> Path:
    """A temporary name beside ``final``, different for each process and thread."""
    return final.with_name(f"{final.name[:16]}.{os.getpid()}-{threading.get_ident()}.part")


def publish(source: Path, final: Path) -> bool:
    """Give the complete file ``source`` its final name. ``False`` if the name is taken:
    then nothing is changed, and the caller compares the contents."""
    if os.name == "nt":  # pragma: no cover - Windows only
        try:
            patiently(lambda: os.rename(source, final))  # refuses an existing name
        except FileExistsError:
            return False
    else:
        try:
            os.link(source, final)
        except FileExistsError:
            return False
        os.unlink(source)
    with suppress(PermissionError):  # a protection against accidents, not a guarantee
        final.chmod(0o444)
    sync_folder(final.parent)
    return True


def sync_folder(folder: Path) -> None:
    """Make a new name durable. Windows has no equivalent (P2-D09)."""
    if os.name == "nt":  # pragma: no cover - Windows only
        return
    descriptor = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def remove(path: Path) -> None:
    """Remove a temporary file. Final files are never removed by QEQ's writers."""
    with suppress(FileNotFoundError):
        patiently(lambda: path.unlink())


def write_new(final: Path, content: bytes, step: Step = no_step) -> bool:
    """Write ``content`` as the new file ``final``. ``False`` if the name was taken."""
    part = temporary(final)
    try:
        final.parent.mkdir(parents=True, exist_ok=True)
        try:
            with part.open("wb") as file:
                half = len(content) // 2
                file.write(content[:half])
                step("half written")
                file.write(content[half:])
                file.flush()
                os.fsync(file.fileno())
            step("written")
            if sha256(part.read_bytes()).digest() != sha256(content).digest():
                raise StorageError("the disk returned other bytes", details={"reason": "read_back"})
            return publish(part, final)
        finally:
            remove(part)
    except OSError as error:
        raise StorageError(
            f"cannot write to the data folder: {error.strerror}",
            details={"reason": "os_error", "errno": error.errno},
        ) from error
