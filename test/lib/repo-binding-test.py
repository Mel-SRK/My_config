import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
root = Path(sys.argv[1]).resolve()


def passed(description):
    print("ok", description, flush=True)


def copy_repo(destination):
    destination.mkdir(parents=True)
    for item in root.iterdir():
        if item.name == ".git":
            continue
        if item.is_dir():
            shutil.copytree(item, destination / item.name, symlinks=True)
        else:
            shutil.copy2(item, destination / item.name)


with tempfile.TemporaryDirectory(prefix="mycfg-repo-binding.") as directory:
    tmp = Path(directory)
    home = tmp / "home dir"
    work = tmp / "unrelated cwd"
    run_dir = tmp / "run"
    stub_bin = tmp / "bin"
    for folder in (home, work, run_dir, stub_bin):
        folder.mkdir()
    (stub_bin / "noctalia").write_text("#!/bin/sh\nexit 1\n")
    (stub_bin / "niri").write_text("#!/bin/sh\n[ \"$1 $2 $3\" = \"msg --json casts\" ] && echo '[]'\nexit 0\n")
    (stub_bin / "busctl").write_text("#!/bin/sh\necho 'b false'\n")
    for script in stub_bin.iterdir():
        script.chmod(0o755)
    env = {
        "HOME": str(home), "PATH": f"{stub_bin}:/usr/local/bin:/usr/bin:/bin",
        "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_STATE_HOME": str(home / ".local/state"), "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_RUNTIME_DIR": str(run_dir), "TMPDIR": str(tmp), "LC_ALL": "C",
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={run_dir}/no-bus", "GSETTINGS_BACKEND": "keyfile",
    }
    first = (tmp / "checkout one" / "My_config").resolve()
    second = (tmp / "checkout two" / "My_config").resolve()
    failed = (tmp / "checkout fail" / "My_config").resolve()
    for repo in (first, second, failed):
        copy_repo(repo)
    record = home / ".local/state/my_config/repo"
    helper = home / ".local/bin/mycfg-desktop"

    def install(repo, expected=0):
        result = subprocess.run([str(repo / "install.sh"), "--apply"], cwd=work, env=env,
                                text=True, capture_output=True, timeout=180)
        assert result.returncode == expected, (repo, result.stdout[-4000:], result.stderr[-4000:])
        return result

    def cli(*args, override=None, expected=0):
        current = env | ({"MYCONFIG_REPO": str(override)} if override else {})
        result = subprocess.run([str(helper), *args], env=current, text=True, capture_output=True, timeout=90)
        payload = json.loads(result.stdout)
        assert (result.returncode == 0) == (expected == 0), (args, payload, result.stderr)
        assert payload["ok"] == (expected == 0), (args, payload)
        return payload

    def workspace(*args, override=None):
        checks = cli("maintenance", *args, override=override)["checks"]
        return next(check for check in checks if check["name"] == "工作区")

    plan = subprocess.run([str(first / "install.sh")], cwd=work, env=env, text=True,
                          capture_output=True, timeout=60)
    assert plan.returncode == 0, plan.stderr
    assert not record.exists() and not helper.exists()
    passed("计划模式不写工作区记录，也不安装命令")

    installed = install(first)
    assert "绑定" in installed.stdout
    assert record.read_text() == f"repo={first}\n"
    assert record.stat().st_mode & 0o777 == 0o600
    assert os.access(helper, os.X_OK)
    portal = cli("portal-status")
    assert portal["synced"] is True and len(portal["interfaces"]) == 2
    check = workspace()
    assert check["state"] == "ok"
    assert f"写入目标：{first}" in check["text"] and "来源：安装记录" in check["text"]
    assert f"安装记录：{record}" in check["text"]
    passed("任意目录安装后记录实际 checkout，已装命令读取 Portal 状态并在维护页显示目标")

    install(first)
    assert record.read_text() == f"repo={first}\n"
    checkout = subprocess.run([str(first / "local/bin/mycfg-desktop"), "portal-status"], env=env,
                              text=True, capture_output=True, timeout=90)
    assert checkout.returncode == 0 and json.loads(checkout.stdout)["synced"] is True
    direct = subprocess.run([str(first / "local/bin/mycfg-desktop"), "maintenance"], env=env,
                            text=True, capture_output=True, timeout=90)
    direct_payload = json.loads(direct.stdout)
    direct_check = next(item for item in direct_payload["checks"] if item["name"] == "工作区")
    assert "来源：当前检出" in direct_check["text"] and f"写入目标：{first}" in direct_check["text"]
    passed("重复安装保持记录，从 checkout 直接运行仍定位该 checkout")

    record.unlink()
    compatibility = (home / "Projects/My_config").resolve()
    copy_repo(compatibility)
    fallback = workspace()
    assert fallback["state"] == "ok" and f"写入目标：{compatibility}" in fallback["text"]
    assert "来源：默认路径" in fallback["text"]
    passed("旧安装没有记录时兼容默认 ~/Projects/My_config")

    install(first)
    override = workspace(override=second)
    assert override["state"] == "ok" and f"写入目标：{second}" in override["text"]
    assert "来源：MYCONFIG_REPO 环境变量" in override["text"]
    assert record.read_text() == f"repo={first}\n"
    passed("MYCONFIG_REPO 显式覆盖安装记录")

    moved = (tmp / "checkout moved" / "My_config").resolve()
    moved.parent.mkdir()
    first.rename(moved)
    portal_live = home / ".config/xdg-desktop-portal/niri-portals.conf"
    portal_before = portal_live.read_text()
    moved_status = cli("portal-status", expected=1)
    assert str(first) in moved_status["error"] and "安装记录" in moved_status["error"]
    assert portal_live.read_text() == portal_before and record.read_text() == f"repo={first}\n"
    invalid = workspace()
    assert invalid["state"] == "error" and f"写入目标：{first}" in invalid["text"]
    assert str(record) in invalid["text"] and "不可读" in invalid["text"]
    passed("记录指向已移走目录时明确报错，不改写其他检出")

    install(moved)
    assert record.read_text() == f"repo={moved}\n"
    assert cli("portal-status")["synced"] is True
    assert f"写入目标：{moved}" in workspace()["text"]
    passed("从新路径重复安装后原子重绑")

    broken_manifest = failed / "MANIFEST.tsv"
    saved_manifest = broken_manifest.read_bytes()
    broken_manifest.write_text("missing\t~/.config/missing\tuser\tfixture\n")
    try:
        install(failed, expected=1)
    finally:
        broken_manifest.write_bytes(saved_manifest)
    assert record.read_text() == f"repo={moved}\n"
    assert cli("portal-status")["synced"] is True
    passed("安装失败不覆盖上次成功记录")

    state_dir = record.parent
    state_dir.chmod(0o500)
    try:
        refused = install(failed, expected=1)
    finally:
        state_dir.chmod(0o700)
    assert "无法写入 My_config 工作区记录" in refused.stderr
    assert record.read_text() == f"repo={moved}\n" and cli("portal-status")["synced"] is True
    install(failed)
    assert record.read_text() == f"repo={failed}\n"
    passed("记录写入失败保留旧绑定，修好后重试更新")

    live = portal_live.read_text()
    state = home / ".local/state/my_config/desktop"
    state.mkdir(parents=True, exist_ok=True)
    pending = state / "portal-pending.json"
    pending.write_text(json.dumps({"repo": str(failed), "before": live,
                                   "after": live + "# pending from failed checkout\n"}))
    install(moved)
    refused = cli("portal-status", expected=1)
    assert str(failed) in refused["error"] and "另一 My_config 工作区" in refused["error"]
    assert pending.exists() and portal_live.read_text() == live
    settled = cli("portal-status", override=failed)
    assert settled["notice"] == "已清理未完成的 Portal 修改"
    assert not pending.exists() and portal_live.read_text() == live
    passed("换绑后拒绝回退其他 checkout 的 Portal 待提交状态，用原检出可清理")

    display_pending = state / "display-pending.json"
    display_live = home / ".config/kanshi/config"
    display_before = display_live.read_text()
    display_pending.write_text(json.dumps({
        "id": "fixture", "repo": str(failed), "deadline": time.time() + 300,
        "before": display_before, "after": display_before,
    }))
    refusal = cli("display-cancel", "fixture", expected=1)
    assert str(failed) in refusal["error"] and "另一 My_config 工作区" in refusal["error"]
    assert display_pending.exists() and display_live.read_text() == display_before
    display_pending.unlink()
    passed("换绑后拒绝回退其他 checkout 的显示预览")

    trailing = (tmp / "checkout trailing space " / "My_config ").resolve()
    copy_repo(trailing)
    install(trailing)
    assert record.read_text() == f"repo={trailing}\n"
    assert cli("portal-status")["synced"] is True
    assert f"写入目标：{trailing}" in workspace()["text"]
    passed("记录保留路径末尾空格，含末尾空格的已装命令可正常定位")

    newline = (tmp / "checkout-line\n").resolve()
    copy_repo(newline)
    before_record = record.read_bytes()
    refused = install(newline, expected=2)
    assert "含换行" in refused.stderr and "单行安装记录" in refused.stderr
    assert record.read_bytes() == before_record and cli("portal-status")["synced"] is True
    assert not list(record.parent.glob(".repo.*"))
    passed("含换行路径在复制或写记录前被拒绝，旧记录和已装命令保持可用")

    record.unlink()
    record.mkdir()
    marker = record / "user-marker"
    marker.write_text("keep\n")
    refused = install(moved, expected=1)
    assert "绑定" not in refused.stdout
    assert "无法写入 My_config 工作区记录" in refused.stderr and "必须是普通文件" in refused.stderr
    assert record.is_dir() and marker.read_text() == "keep\n"
    assert not list(record.parent.glob(".repo.*")) and not list(record.glob(".repo.*"))
    assert "普通文件" in cli("portal-status", expected=1)["error"]
    marker.unlink()
    record.rmdir()
    install(moved)
    assert record.is_file() and record.read_text() == f"repo={moved}\n"
    assert cli("portal-status")["synced"] is True
    passed("记录路径是目录时失败并保留原内容，修正后重试成功")

    record.unlink()
    target = tmp / "record target"
    target.mkdir()
    (target / "user-marker").write_text("keep\n")
    record.symlink_to(target, target_is_directory=True)
    install(moved)
    assert record.is_file() and record.read_text() == f"repo={moved}\n"
    assert (target / "user-marker").read_text() == "keep\n"
    assert not list(target.glob(".repo.*")) and not (target / "repo").exists()
    assert not list(record.parent.glob(".repo.*"))
    assert cli("portal-status")["synced"] is True
    passed("记录是指向目录的链接时原子替换链接本身，不写入目标内容")
