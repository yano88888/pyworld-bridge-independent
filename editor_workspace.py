"""Local draft storage, unrelated to Minecraft execution."""
import json
import os
from pathlib import Path
import tempfile
from contextlib import contextmanager

DEFAULT_RECOVERY = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PyWorldBridgeIndependent" / "drafts.json"
MAX_TABS = 20
MAX_DRAFT_BYTES = 4_000_000

@contextmanager
def own_recovery(path):
    """Stop two Windows processes competing to own the same draft store."""
    if os.name != "nt":
        yield True
        return
    import msvcrt
    handle = None
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        handle = path.with_name("drafts.lock").open("a+b")
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            if exc.errno in (13, 36):
                yield False
            else:
                yield None
        else:
            try:
                yield True
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
    except PermissionError:
        if handle is not None:
            raise
        yield None
    finally:
        if handle is not None:
            handle.close()


def read_drafts(path):
    if path is None or not path.exists():
        return []
    with path.open("rb") as handle:
        data = handle.read(MAX_DRAFT_BYTES + 1)
    if len(data) > MAX_DRAFT_BYTES:
        raise ValueError("下書きファイルが大きすぎます。")
    body = json.loads(data.decode("utf-8"))
    if not isinstance(body, dict) or body.get("version") != 1 or not isinstance(body.get("drafts"), list):
        raise ValueError("下書きファイルの形式が不正です。")
    return [item for item in body["drafts"][:MAX_TABS]
            if isinstance(item, dict) and isinstance(item.get("source"), str) and isinstance(item.get("name"), str)]

def write_drafts(path, drafts):
    if path is None or (not drafts and not path.exists()):
        return
    binary = json.dumps({"version": 1, "drafts": drafts}, ensure_ascii=False).encode("utf-8")
    if len(binary) > MAX_DRAFT_BYTES:
        raise ValueError("下書きの合計が4 MBを超えています。ファイルを保存してください。")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".draft-", delete=False) as handle:
            temp = Path(handle.name)
            handle.write(binary)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
