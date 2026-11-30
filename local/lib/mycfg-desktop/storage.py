import ctypes
from contextlib import contextmanager
import difflib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile


DISPLAY = "kanshi/config"
PORTAL = "xdg-desktop-portal/niri-portals.conf"
CONFIG_LIMIT = 512 * 1024


class Problem(Exception):
    pass


def run(*argv, check=True, timeout=4):
    try:
        result = subprocess.run(argv, text=True, encoding="utf-8", errors="replace",
                                capture_output=True, timeout=timeout, env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Problem(f"{Path(argv[0]).name} 执行失败：{error}") from error
    if check and result.returncode:
        message = result.stderr.strip() or result.stdout.strip()
        raise Problem(f"{Path(argv[0]).name} 退出 {result.returncode}：{message}")
    return result


def read(path, *, missing=False, limit=CONFIG_LIMIT):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        if missing:
            return None
        raise
    before = os.fstat(fd)
    if not stat.S_ISREG(before.st_mode):
        os.close(fd)
        raise Problem(f"{path} 必须是普通文件")
    with os.fdopen(fd, "rb") as stream:
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    if len(data) > limit or (before.st_ctime_ns, before.st_size) != (after.st_ctime_ns, after.st_size):
        raise Problem(f"{path} 太大或正在被改写，请重新读取")
    return data.decode("utf-8")


def revision(text):
    if text is None:
        return "missing"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def exchange(first, second):
    # Atomically retain the displaced file so an editor racing the final write
    # cannot lose its save between our comparison and the rename.
    libc = ctypes.CDLL(None, use_errno=True)
    result = libc.renameat2(-100, os.fsencode(first), -100, os.fsencode(second), 2)
    if result != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(second))


def write_if(path, before, after):
    if read(path, missing=True) != before:
        raise Problem(f"{path} 已被其他程序修改，请刷新")
    if before == after:
        return
    mode = path.stat(follow_symlinks=False).st_mode & 0o777 if before is not None else 0o600
    fd, name = tempfile.mkstemp(prefix=".mycfg-desktop-", dir=path.parent)
    staged = Path(name)
    keep = False
    try:
        with os.fdopen(fd, "wb") as stream:
            if after is not None:
                stream.write(after.encode("utf-8"))
            os.fchmod(stream.fileno(), mode)
            stream.flush()
            os.fsync(stream.fileno())
        if after is None:
            os.replace(path, staged)
            keep = True
            if read(staged) == before:
                keep = False
                return
            try:
                os.link(staged, path, follow_symlinks=False)
                keep = False
            except FileExistsError:
                pass
            saved = f"，移出的文件留在 {staged}" if keep else ""
            raise Problem(f"{path} 清理期间发生冲突{saved}")
        if before is None:
            os.link(staged, path, follow_symlinks=False)
            return
        exchange(staged, path)
        keep = True
        try:
            if read(staged) == before and read(path) == after:
                keep = False
                return
        except (OSError, ValueError, Problem):
            pass  # A concurrent editor may have replaced either file with unreadable content.
        try:
            if read(path, missing=True) == after:
                exchange(staged, path)
                keep = read(staged) != after
        except (OSError, ValueError, Problem):
            pass  # Report the retained file even if the repair itself failed.
        saved = f"，交换时的文件留在 {staged}" if keep else ""
        raise Problem(f"{path} 写入期间发生冲突{saved}")
    finally:
        if not keep:
            staged.unlink(missing_ok=True)


class Workspace:
    def __init__(self, entry):
        self.entry = entry.resolve()
        self.home = Path.home()
        state_home = Path(os.environ.get("XDG_STATE_HOME") or self.home / ".local/state")
        self.state = state_home / "my_config/desktop"
        self.record = state_home / "my_config/repo"
        self.record_error = None
        # install.sh --apply 把本次检出的绝对路径写进上面这一行记录。显式
        # MYCONFIG_REPO 仍优先；从检出直接运行 helper 时用该检出；老安装没有
        # 记录时保持原来的默认路径。
        checkout = self.entry.parents[2] if len(self.entry.parents) > 2 else None
        override = os.environ.get("MYCONFIG_REPO")
        if override:
            self.repo = Path(override).expanduser().resolve()
            self.source = "MYCONFIG_REPO 环境变量"
        elif checkout is not None and (checkout / "MANIFEST.tsv").is_file():
            self.repo = checkout
            self.source = "当前检出"
        else:
            recorded = self._recorded_repo()
            if recorded is not None:
                self.repo, self.source = recorded, "安装记录"
            elif self.record_error is not None:
                self.repo, self.source = self.home / "Projects/My_config", "安装记录（无效）"
            else:
                self.repo, self.source = self.home / "Projects/My_config", "默认路径（旧安装兼容）"

    def _recorded_repo(self):
        try:
            text = read(self.record, missing=True, limit=4096)
        except (OSError, UnicodeError, Problem) as error:
            self.record_error = f"无法读取 My_config 安装记录 {self.record}：{error}"
            return None
        if text is None:
            return None
        # 只去掉记录格式自己的行尾换行；路径末尾的空格和制表符是实际路径的
        # 一部分，不能 strip。
        value = text[:-1] if text.endswith("\n") else text
        if value.startswith("repo="):
            value = value.removeprefix("repo=")
        if not value.startswith("/") or "\n" in value:
            self.record_error = (f"My_config 安装记录 {self.record} 格式不可识别："
                                 "应为一行 repo=绝对路径（路径可含空格，不能含换行）；"
                                 "请重新运行 install.sh --apply 或设置 MYCONFIG_REPO")
            return None
        return Path(value).resolve()

    def binding(self):
        manifest = self.repo / "MANIFEST.tsv"
        error = self.record_error
        if error is None and not manifest.is_file():
            if self.source == "安装记录":
                error = (f"安装记录指向的 My_config 工作区不可读：{self.repo}（记录：{self.record}）；"
                         "请重新运行该检出的 install.sh --apply 或设置 MYCONFIG_REPO")
            else:
                error = (f"My_config 工作区不可读：{self.repo}（来源：{self.source}，缺少 MANIFEST.tsv）；"
                         "请检查路径或设置 MYCONFIG_REPO")
        return {"repo": str(self.repo), "source": self.source, "record": str(self.record),
                "valid": error is None, "error": error}

    def paths(self, name):
        if self.record_error is not None:
            raise Problem(self.record_error)
        if not (self.repo / "MANIFEST.tsv").is_file():
            if self.source == "安装记录":
                raise Problem(f"安装记录指向的 My_config 工作区不可读：{self.repo}（记录：{self.record}）；"
                              "请重新运行该检出的 install.sh --apply 或设置 MYCONFIG_REPO")
            raise Problem(f"My_config 工作区不可读：{self.repo}（可设置 MYCONFIG_REPO）")
        return self.home / ".config" / name, self.repo / name

    @contextmanager
    def locked(self):
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.state / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "r") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield

    def load(self, name):
        path = self.state / name
        try:
            text = read(path, missing=True, limit=8 * 1024 * 1024)
            if text is None:
                return None
            record = json.loads(text)
            if not isinstance(record, dict):
                raise ValueError("预期为 JSON 对象")
            return record
        except (OSError, ValueError, Problem) as error:
            raise Problem(f"无法读取恢复记录 {path}：{error}") from error

    def save(self, name, data):
        # The workspace lock covers private transaction records. Keep atomically
        # replacing them even when snapshots are larger than a configuration file.
        fd, staged = tempfile.mkstemp(prefix=".record-", dir=self.state)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(staged, self.state / name)
        finally:
            Path(staged).unlink(missing_ok=True)


def paired(workspace, name, expected=None):
    live, source = workspace.paths(name)
    current, repo = read(live), read(source)
    if expected is not None:
        if current != repo:
            raise Problem(f"{name} 与 My_config 有差异，请先在维护页核对两份改动")
        if revision(current) != expected:
            raise Problem(f"{name} 已更新，请刷新后重试")
    return live, source, current, repo


def diff(current, repo, name):
    return "".join(difflib.unified_diff(repo.splitlines(keepends=True), current.splitlines(keepends=True),
                                        fromfile=f"My_config/{name}", tofile=f"实机/{name}"))


def save_pair(live, source, original, candidate):
    write_if(live, original, candidate)
    source_written = False
    try:
        if read(live) != candidate:
            raise Problem(f"{live} 在同步期间被修改")
        write_if(source, original, candidate)
        source_written = True
        if read(live) != candidate or read(source) != candidate:
            raise Problem("实机或 My_config 在同步期间被修改")
    except (OSError, UnicodeError, Problem) as error:
        conflicts = []
        for path in (source, live) if source_written else (live,):
            try:
                write_if(path, candidate, original)
            except (OSError, UnicodeError, Problem) as rollback:
                conflicts.append(str(rollback))
        if conflicts:
            raise Problem(f"{error}；回退时保留了并发修改：{'；'.join(conflicts)}") from error
        raise
