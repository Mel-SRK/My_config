import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from unittest.mock import patch

sys.dont_write_bytecode = True
root = Path(sys.argv[1]).resolve()


def passed(description):
    print("ok", description, flush=True)


def eventually(predicate):
    deadline = time.monotonic() + 7
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("detached rollback did not finish")


def desktop_entry(tmp, env):
    start, shortcuts = "bar.default.start", "control_center.shortcuts"
    launcher = "mycfg/desktop:launcher"
    old_types = ["wifi", "bluetooth", "mycfg/desktop:caffeine", "nightlight", "notification", "power_profile"]
    initial = {
        start: '[ "sysmon", "ram", "media" ]',
        shortcuts: "[" + ", ".join('{type = "' + key + '"}' for key in old_types) + "]",
        "bar.default.center": '["workspaces"]', "bar.default.end": '["clock", "tray"]',
        "bar.external.start": '["network"]', "wallpaper.path": '"fixture.png"',
        "desktop_widgets.widget_order": '["widget-1"]', "plugins.enabled": '["mine/keep", "mycfg/desktop"]',
    }
    state = tmp / "noctalia-runtime.json"
    state.write_text(json.dumps(initial))
    backup = tmp / "entry.json"
    tool = root / "tool/mycfg-noctalia-entry"

    def command(action, path=backup, expected=0):
        result = subprocess.run([tool, action, path], env=env, text=True, capture_output=True, timeout=8)
        assert result.returncode == expected, (result.stdout, result.stderr)

    def read_values():
        return json.loads(state.read_text())

    command("apply")
    updated = read_values()
    before = backup.read_bytes()
    assert set(json.loads(before)) == {start, shortcuts} and backup.stat().st_mode & 0o777 == 0o600
    assert tomllib.loads("v = " + updated[start])["v"] == [launcher, "sysmon", "ram", "media"]
    assert [item["type"] for item in tomllib.loads("v = " + updated[shortcuts])["v"]] == [
        "wifi", "bluetooth", "caffeine", "nightlight", "notification", "power_profile",
    ]
    assert all(updated[key] == initial[key] for key in initial.keys() - {start, shortcuts})
    command("apply")
    assert read_values() == updated and backup.read_bytes() == before
    passed("部署专用顶栏入口可重复执行，迁移旧防休眠项，保留其他设置")

    other_change = {"wallpaper.path": '"new.png"'}
    conflict = updated | {start: '["sysmon", "clock"]'} | other_change
    state.write_text(json.dumps(conflict))
    command("restore", expected=1)
    assert read_values() == conflict
    state.write_text(json.dumps(updated | other_change))
    command("restore")
    command("restore")
    assert read_values() == initial | other_change
    blocked = tmp / "noctalia-blocked-key"
    blocked.write_text(shortcuts)
    command("apply", tmp / "failed-entry.json", expected=1)
    assert read_values() == initial | other_change
    blocked.unlink()
    passed("回退只恢复变更项，保留其他改动，目标冲突或第二项失败时不覆盖")


def noctalia_post(tmp, home, env):
    start, shortcuts = "bar.default.start", "control_center.shortcuts"
    runtime = tmp / "noctalia-runtime.json"
    entry_state = home / ".local/state/my_config/noctalia-entry"
    legacy = {
        start: '[ "sysmon", "ram", "media" ]',
        shortcuts: '[{type = "wifi"}, {type = "mycfg/desktop:caffeine"}]',
        "idle.behavior.lock-and-suspend.enabled": "true",
        "wallpaper.path": '"gui-choice.png"',
        "plugins.enabled": '["mycfg/desktop"]',
    }
    runtime.write_text(json.dumps(legacy))
    post = [root / "tool/mycfg-post", "--apply"]
    post_env = env | {"GSETTINGS_BACKEND": "keyfile"}

    def run_post(expected):
        result = subprocess.run(post, env=post_env, text=True, capture_output=True, timeout=10)
        assert result.returncode == expected, (result.stdout, result.stderr)
        return result

    run_post(0)
    merged = json.loads(runtime.read_text())
    assert tomllib.loads("v = " + merged[start])["v"] == ["mycfg/desktop:launcher", "sysmon", "ram", "media"]
    assert [item["type"] for item in tomllib.loads("v = " + merged[shortcuts])["v"]] == ["wifi", "caffeine"]
    assert merged["idle.behavior.lock-and-suspend.enabled"] == "true"
    assert merged["wallpaper.path"] == legacy["wallpaper.path"] and merged["plugins.enabled"] == legacy["plugins.enabled"]
    backups = sorted(entry_state.glob("entry.*/entry.json"))
    assert len(backups) == 1 and backups[0].stat().st_mode & 0o777 == 0o600
    assert set(json.loads(backups[0].read_text())) == {start, shortcuts}
    passed("收尾按 IPC 定向合并升级入口，只备份变更项并保留其他运行态选择")

    run_post(0)
    assert json.loads(runtime.read_text()) == merged
    assert sorted(entry_state.glob("entry.*/entry.json")) == backups
    passed("重复收尾不重写运行态，也不新增备份")

    (tmp / "noctalia-offline").touch()
    before = runtime.read_bytes()
    result = run_post(0)
    assert "Noctalia IPC 未运行" in result.stdout and "mycfg-noctalia-entry apply" in result.stdout
    assert runtime.read_bytes() == before
    (tmp / "noctalia-offline").unlink()
    passed("Noctalia IPC 不在时收尾成功，只打印后续步骤且不改运行态")

    runtime.write_text(json.dumps(legacy))
    (tmp / "noctalia-blocked-key").write_text(start)
    result = run_post(1)
    assert "Noctalia 入口合并失败" in result.stderr and "mycfg-noctalia-entry apply" in result.stderr
    assert json.loads(runtime.read_text()) == legacy
    (tmp / "noctalia-blocked-key").unlink()
    passed("入口合并写入失败时保留整份运行态并给出重试命令")


def mime_defaults(tmp, home, env, cli):
    applications = home / ".local/share/applications"
    applications.mkdir(parents=True)

    def desktop(name, types):
        (applications / f"{name}.desktop").write_text(
            f"[Desktop Entry]\nType=Application\nName={name}\nExec=/usr/bin/true\nMimeType={types};\n")

    for name in ("old", "new"):
        desktop(name, "text/plain")
    desktop("partial", "text/html")
    (applications / "duplicate.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Duplicate\nExec=/usr/bin/true\n"
        "StartupWMClass=Duplicate\nStartupWMClass=duplicate\n"
        "MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;\n")
    mime = home / ".config/mimeapps.list"
    mime.write_text("[Default Applications]\ntext/plain=old.desktop;\napplication/zip=other.desktop;\n"
                    "[Added Associations]\ntext/plain=external.desktop;\n")
    m = cli("mime-status")
    cli("mime-set", m["revision"], "text/plain", "new.desktop")
    assert mime.read_text() == ("[Default Applications]\ntext/plain=new.desktop;old.desktop;\n"
                                "application/zip=other.desktop;\n[Added Associations]\ntext/plain=external.desktop;\n")
    status = cli("mime-status")
    plain = next(item for item in status["types"] if item["name"] == "text/plain")
    assert plain["current"] == "new.desktop"
    web = next(item for item in status["types"] if item["name"] == "text/html")
    available = {item["id"] for item in web["available"]}
    assert "partial.desktop" not in available
    assert {"google-chrome.desktop", "firefox.desktop", "duplicate.desktop"} <= available
    passed("真实 xdg-mime 查询验证单类型默认，网页组候选必须声明全部键，重复字段可读")

    mime.write_text("[Default Applications]\nx-scheme-handler/https=firefox.desktop;\n"
                    "application/zip=other.desktop;\n"
                    "[Added Associations]\nx-scheme-handler/https=firefox.desktop;\n")
    snapshot = mime.read_text()
    preview = cli("mime-defaults")
    assert preview["applied"] is False
    assert [item["mime"] for item in preview["changes"]] == [
        "text/html", "x-scheme-handler/http", "inode/directory", "x-scheme-handler/mailto",
    ]
    assert preview["kept"] == [{"mime": "x-scheme-handler/https", "app": "firefox.desktop"}]
    assert mime.read_text() == snapshot
    applied = cli("mime-defaults", "--apply")
    assert applied["applied"] is True
    text = mime.read_text()
    assert "x-scheme-handler/https=firefox.desktop;" in text
    for line in ("text/html=google-chrome.desktop;", "x-scheme-handler/http=google-chrome.desktop;",
                 "inode/directory=org.gnome.Nautilus.desktop;",
                 "x-scheme-handler/mailto=org.mozilla.Thunderbird.desktop;"):
        assert line in text
    assert "application/zip=other.desktop;" in text
    assert "[Added Associations]\nx-scheme-handler/https=firefox.desktop;" in text
    first = mime.read_text()
    again = cli("mime-defaults", "--apply")
    assert again["changes"] == [] and again["applied"] is False and mime.read_text() == first
    status = cli("mime-status")
    web = next(item for item in status["types"] if item["name"] == "text/html")
    assert web["current"] == "google-chrome.desktop"
    assert {item["mime"]: item["current"] for item in web["currents"]} == {
        "text/html": "google-chrome.desktop",
        "x-scheme-handler/http": "google-chrome.desktop",
        "x-scheme-handler/https": "firefox.desktop",
    }
    directory = next(item for item in status["types"] if item["name"] == "inode/directory")
    mail = next(item for item in status["types"] if item["name"] == "x-scheme-handler/mailto")
    assert directory["current"] == "org.gnome.Nautilus.desktop"
    assert mail["current"] == "org.mozilla.Thunderbird.desktop"
    passed("新装只补缺失的 MIME 键，保留用户明确设置与其他组，重复安装无变化")

    data_mime = applications / "mimeapps.list"
    mime.write_text("[Default Applications]\napplication/zip=other.desktop;\n")
    data_mime.write_text("[Default Applications]\nx-scheme-handler/https=firefox.desktop;\n")
    preview = cli("mime-defaults")
    assert preview["kept"] == [{"mime": "x-scheme-handler/https", "app": "firefox.desktop"}]
    assert "x-scheme-handler/https" not in [item["mime"] for item in preview["changes"]]
    data_snapshot = data_mime.read_text()
    applied = cli("mime-defaults", "--apply")
    assert applied["applied"] is True and data_mime.read_text() == data_snapshot
    assert "x-scheme-handler/https=" not in mime.read_text()
    web = next(item for item in cli("mime-status")["types"] if item["name"] == "text/html")
    assert {item["mime"]: item["current"] for item in web["currents"]}["x-scheme-handler/https"] == "firefox.desktop"
    passed("旧 XDG_DATA_HOME 显式默认保留，kept 报告实际 Firefox")
    data_mime.unlink()

    data_scoped = applications / "niri-mimeapps.list"
    data_scoped.write_text("[Default Applications]\ntext/html=firefox.desktop;\n")
    mime.write_text("[Default Applications]\napplication/zip=other.desktop;\n")
    preview = cli("mime-defaults")
    assert preview["kept"] == [{"mime": "text/html", "app": "firefox.desktop"}]
    data_scoped_snapshot = data_scoped.read_text()
    applied = cli("mime-defaults", "--apply")
    assert applied["applied"] is True and data_scoped.read_text() == data_scoped_snapshot
    assert "text/html=" not in mime.read_text()
    web = next(item for item in cli("mime-status")["types"] if item["name"] == "text/html")
    assert {item["mime"]: item["current"] for item in web["currents"]}["text/html"] == "firefox.desktop"
    passed("XDG_DATA_HOME 桌面专属显式默认保留")
    data_scoped.unlink()

    legacy = applications / "defaults.list"
    legacy.write_text("[Default Applications]\ntext/html=firefox.desktop;\n")
    mime.write_text("[Default Applications]\napplication/zip=other.desktop;\n")
    preview = cli("mime-defaults")
    assert preview["kept"] == [{"mime": "text/html", "app": "firefox.desktop"}]
    legacy_snapshot = legacy.read_text()
    applied = cli("mime-defaults", "--apply")
    assert applied["applied"] is True and legacy.read_text() == legacy_snapshot
    assert "text/html=" not in mime.read_text()
    web = next(item for item in cli("mime-status")["types"] if item["name"] == "text/html")
    assert {item["mime"]: item["current"] for item in web["currents"]}["text/html"] == "firefox.desktop"
    passed("旧 defaults.list 显式默认保留，不写通用用户配置")
    legacy.unlink()

    m = cli("mime-status")
    web = next(item for item in m["types"] if item["name"] == "text/html")
    mixed = {item["mime"]: item["current"] for item in web["currents"]}
    assert len(set(mixed.values())) > 1
    cli("mime-set", m["revision"], "text/html", "firefox.desktop")
    text = mime.read_text()
    for key in ("text/html", "x-scheme-handler/http", "x-scheme-handler/https"):
        assert f"{key}=firefox.desktop;" in text
    web = next(item for item in cli("mime-status")["types"] if item["name"] == "text/html")
    assert {item["mime"]: item["current"] for item in web["currents"]} == {
        "text/html": "firefox.desktop", "x-scheme-handler/http": "firefox.desktop",
        "x-scheme-handler/https": "firefox.desktop",
    }
    passed("网页组混合时一次选择统一 http/https/HTML，保留完整回退顺序")

    scoped = home / ".config/niri-mimeapps.list"
    mime.write_text("[Default Applications]\napplication/zip=other.desktop;\n")
    scoped.write_text("[Default Applications]\ntext/html=firefox.desktop;\n")
    result = cli("mime-defaults", "--apply")
    assert result["file"] == str(scoped)
    text = scoped.read_text()
    assert "text/html=firefox.desktop;" in text
    for line in ("x-scheme-handler/http=google-chrome.desktop;", "x-scheme-handler/https=google-chrome.desktop;",
                 "inode/directory=org.gnome.Nautilus.desktop;",
                 "x-scheme-handler/mailto=org.mozilla.Thunderbird.desktop;"):
        assert line in text
    assert mime.read_text() == "[Default Applications]\napplication/zip=other.desktop;\n"
    assert cli("mime-status")["file"] == str(scoped)
    passed("桌面特定 mimeapps 优先，补齐只写实际读取的文件，通用文件不变")

    # 无图形会话：不猜 niri，只读写通用文件；专属文件留给对应桌面环境。
    mime.write_text("[Default Applications]\napplication/zip=other.desktop;\n")
    scoped.write_text("[Default Applications]\ntext/html=firefox.desktop;\n")
    desktop_context = env.pop("XDG_CURRENT_DESKTOP")
    try:
        preview = cli("mime-defaults")
        assert preview["file"] == str(mime)
        assert "text/html" in [item["mime"] for item in preview["changes"]]
        assert preview["kept"] == []
        assert "text/html=firefox.desktop;" in scoped.read_text()
        applied = cli("mime-defaults", "--apply")
        assert applied["applied"] is True
        assert "text/html=google-chrome.desktop;" in mime.read_text()
        assert scoped.read_text() == "[Default Applications]\ntext/html=firefox.desktop;\n"
        web = next(item for item in cli("mime-status")["types"] if item["name"] == "text/html")
        assert {item["mime"]: item["current"] for item in web["currents"]}["text/html"] == "google-chrome.desktop"
    finally:
        env["XDG_CURRENT_DESKTOP"] = desktop_context
    web = next(item for item in cli("mime-status")["types"] if item["name"] == "text/html")
    assert {item["mime"]: item["current"] for item in web["currents"]}["text/html"] == "firefox.desktop"
    passed("无 XDG_CURRENT_DESKTOP 时只读写通用 mimeapps.list，专属文件保留")

    scoped.unlink()
    mime.write_text("[Default Applications]\napplication/zip=other.desktop;\n")
    system = tmp / "system/applications"
    system.mkdir(parents=True)
    (system / "mimeapps.list").write_text("[Default Applications]\ntext/html=firefox.desktop;\n")
    env["XDG_DATA_DIRS"] = f"{tmp / 'files'}:{tmp / 'system'}"
    web = next(item for item in cli("mime-status")["types"] if item["name"] == "text/html")
    assert web["current"] == "firefox.desktop"
    result = cli("mime-defaults", "--apply")
    assert {"mime": "text/html", "app": "google-chrome.desktop"} in result["changes"]
    web = next(item for item in cli("mime-status")["types"] if item["name"] == "text/html")
    assert web["current"] == "google-chrome.desktop"
    passed("系统关联只作回退，用户文件补齐 Chrome 后实际默认随之切换")

    fixture_apps = tmp / "files/applications"
    (fixture_apps / "org.gnome.Nautilus.desktop").unlink()
    (fixture_apps / "org.mozilla.Thunderbird.desktop").unlink()
    mime.write_text("[Default Applications]\napplication/zip=other.desktop;\n")
    result = cli("mime-defaults", "--apply")
    skipped = {item["mime"]: item["reason"] for item in result["skipped"]}
    assert "候选未安装" in skipped["inode/directory"]
    assert "候选未安装" in skipped["x-scheme-handler/mailto"]
    assert "inode/directory=" not in mime.read_text()
    desktop("org.gnome.Nautilus", "application/zip")
    result = cli("mime-defaults", "--apply")
    skipped = {item["mime"]: item["reason"] for item in result["skipped"]}
    assert "未声明" in skipped["inode/directory"]
    assert "inode/directory=" not in mime.read_text()
    passed("候选未安装或未声明时跳过对应键，不写占位默认")

    (fixture_apps / "com.google.Chrome.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=google-chrome.desktop\n"
        "Exec=/usr/bin/true\nNoDisplay=true\n"
        "MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;\n")
    (fixture_apps / "okularApplication_pdf.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Okular\n"
        "Exec=/usr/bin/true %U\nNoDisplay=true\n"
        "MimeType=application/pdf;\n")
    dedup_status = cli("mime-status")
    web_ids = [item["id"] for item in next(t for t in dedup_status["types"] if t["name"] == "text/html")["available"]]
    pdf_ids = [item["id"] for item in next(t for t in dedup_status["types"] if t["name"] == "application/pdf")["available"]]
    assert "google-chrome.desktop" in web_ids and "com.google.Chrome.desktop" not in web_ids
    assert "okularApplication_pdf.desktop" in pdf_ids
    (fixture_apps / "com.google.Chrome.desktop").unlink()
    (fixture_apps / "okularApplication_pdf.desktop").unlink()
    passed("同 Name/Exec 的 NoDisplay 别名去重，独立 NoDisplay 处理程序保留")

    chrome = Path("/usr/share/applications/google-chrome.desktop")
    if chrome.is_file() and shutil.which("xdg-mime"):
        real_home = tmp / "real-home"
        real_env = env | {
            "HOME": str(real_home), "XDG_CONFIG_HOME": str(real_home / ".config"),
            "XDG_DATA_HOME": str(real_home / ".local/share"),
            "XDG_STATE_HOME": str(real_home / ".local/state"),
            "XDG_DATA_DIRS": "/usr/local/share:/usr/share", "XDG_CURRENT_DESKTOP": "niri",
        }
        helper = root / "local/bin/mycfg-desktop"
        preview = subprocess.run([helper, "mime-defaults"], env=real_env, text=True,
                                 capture_output=True, timeout=20)
        assert preview.returncode == 0, (preview.stdout, preview.stderr)
        preview_data = json.loads(preview.stdout)
        web_changes = {item["mime"]: item["app"] for item in preview_data["changes"]}
        for key in ("text/html", "x-scheme-handler/http", "x-scheme-handler/https"):
            assert web_changes.get(key) == "google-chrome.desktop"
        assert preview_data["kept"] == [] and preview_data["skipped"] == []
        assert not (real_home / ".config/mimeapps.list").exists()
        applied = subprocess.run([helper, "mime-defaults", "--apply"], env=real_env, text=True,
                                 capture_output=True, timeout=20)
        assert applied.returncode == 0, (applied.stdout, applied.stderr)
        text = (real_home / ".config/mimeapps.list").read_text()
        for key in ("text/html", "x-scheme-handler/http", "x-scheme-handler/https"):
            assert f"{key}=google-chrome.desktop;" in text
            query = subprocess.run(["xdg-mime", "query", "default", key], env=real_env,
                                   text=True, capture_output=True, timeout=10)
            assert query.returncode == 0 and query.stdout.strip() == "google-chrome.desktop"
        passed("本机真实 Chrome desktop 在空 HOME 预览和 --apply 后网页三项均为 Chrome")
    else:
        print("ok 真实 Chrome desktop 不存在，跳过本机 Chrome 验证 # SKIP")
    assert "google-chrome" in (root / "packages/foreign.txt").read_text().splitlines()


def main(tmp):
    home, repo, bin_dir = (tmp / name for name in ("home", "repo", "bin"))
    for folder in (home, repo, bin_dir, tmp / "run", tmp / "files"):
        folder.mkdir()
    env = {
        "HOME": str(home), "PATH": f"{bin_dir}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(tmp / "run"),
        "TMPDIR": str(tmp), "XDG_DATA_HOME": str(home / ".local/share"), "XDG_DATA_DIRS": str(tmp / "files"),
        "XDG_CONFIG_HOME": str(home / ".config"), "XDG_STATE_HOME": str(home / ".local/state"),
        "XDG_CURRENT_DESKTOP": "niri", "MYCFG_DESKTOP_FIXTURE": str(tmp), "MYCONFIG_REPO": str(repo),
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={tmp}/run/no-bus", "WAYLAND_DISPLAY": "fake",
        "NIRI_SOCKET": str(tmp / "run/no-niri"),
        "XDG_DESKTOP_PORTAL_DIR": str(tmp / "portals"),
    }
    applications = tmp / "files/applications"
    applications.mkdir()
    for app, types in {
        "google-chrome.desktop": "text/html;x-scheme-handler/http;x-scheme-handler/https;",
        "firefox.desktop": "text/html;x-scheme-handler/http;x-scheme-handler/https;",
        "org.gnome.Nautilus.desktop": "inode/directory;",
        "org.mozilla.Thunderbird.desktop": "x-scheme-handler/mailto;",
    }.items():
        (applications / app).write_text(
            f"[Desktop Entry]\nType=Application\nName={app}\nExec=/usr/bin/true\nMimeType={types}\n")
    for name in ("niri", "kanshictl", "systemd-run", "systemctl", "busctl", "pacman", "noctalia"):
        script = bin_dir / name
        shutil.copyfile(root / "test/lib/desktop-mocks.py", script)
        script.chmod(0o755)
    plan = subprocess.run([root / "install.sh"], env=env, text=True, capture_output=True, check=True)
    assert "MIME 默认应用：将补齐" in plan.stdout
    assert not (home / ".config/mimeapps.list").exists()
    subprocess.run([root / "install.sh", "--apply"], env=env, check=True, stdout=subprocess.DEVNULL)
    seeded = (home / ".config/mimeapps.list").read_text()
    for line in ("text/html=google-chrome.desktop;", "x-scheme-handler/http=google-chrome.desktop;",
                 "x-scheme-handler/https=google-chrome.desktop;", "inode/directory=org.gnome.Nautilus.desktop;",
                 "x-scheme-handler/mailto=org.mozilla.Thunderbird.desktop;"):
        assert line in seeded
    destination = home / ".local/share/noctalia/plugins/mycfg-desktop"
    assert (destination / "plugin.toml").read_bytes() == (root / "noctalia/plugins/mycfg-desktop/plugin.toml").read_bytes()
    assert all((destination / script).exists() for script in ("panel.luau", "launcher.luau", "shortcut.luau"))
    assert not (destination / "caffeine.luau").exists()
    plugin = tomllib.loads((destination / "plugin.toml").read_text())
    assert [item["id"] for item in plugin["widget"]] == ["launcher"]
    assert [item["id"] for item in plugin["shortcut"]] == ["open"]
    assert (plugin["panel"][0]["placement"], plugin["panel"][0]["position"]) == ("floating", "center")
    with (home / ".config/noctalia/config.toml").open("rb") as stream:
        shell_config = tomllib.load(stream)
    assert shell_config["plugins"]["enabled"] == ["mycfg/desktop"]
    assert [item["type"] for item in shell_config["control_center"]["shortcuts"]] == [
        "wifi", "bluetooth", "caffeine", "nightlight", "notification", "power_profile",
    ]
    shell_state = tomllib.loads((home / ".local/state/noctalia/settings.toml").read_text())
    builtin_templates = shell_state["theme"]["templates"]["builtin_ids"]
    assert "kitty" in builtin_templates and "foot" not in builtin_templates
    assert shell_state["bar"]["default"]["start"] == shell_config["bar"]["default"]["start"] == [
        "mycfg/desktop:launcher", "sysmon", "ram", "media",
    ]
    assert shell_state["idle"]["behavior"]["lock-and-suspend"]["enabled"] is False
    assert shell_config["idle"]["behavior"]["lock-and-suspend"]["enabled"] is False
    dropin = home / ".config/systemd/user/niri-screenshare.service.d/10-mycfg-no-portal-config.conf"
    assert dropin.read_bytes() == b"[Service]\nEnvironment=NIRI_SCREENSHARE_NO_PORTAL_CONFIG=1\n"
    assert "niri-screenshare" not in plugin["dependencies"]
    migration = root / "migrations/20261129120000-prune-noctalia-caffeine.sh"
    migrate = ["bash", "-euo", "pipefail", migration]
    migration_env = env | {"MYCONFIG_REPO": str(root)}
    subprocess.run(migrate, env=migration_env, check=True, stdout=subprocess.DEVNULL)
    legacy = destination / "caffeine.luau"
    legacy.write_text("-- 用户修改的脚本\n")
    subprocess.run(migrate, env=migration_env, check=True, stdout=subprocess.DEVNULL)
    assert legacy.read_text() == "-- 用户修改的脚本\n"
    legacy.unlink()
    executable = home / ".local/bin/mycfg-desktop"
    assert os.access(executable, os.X_OK) and (home / ".local/lib/mycfg-desktop/display.py").is_file()
    passed("正式安装入口在隔离 HOME 安装插件、可执行命令和实现")
    desktop_entry(tmp, env)
    noctalia_post(tmp, home, env)

    display = home / ".config/kanshi/config"
    portal = home / ".config/xdg-desktop-portal/niri-portals.conf"
    display_repo = repo / "kanshi/config"
    portal_repo = repo / "xdg-desktop-portal/niri-portals.conf"
    for file in (display_repo, portal_repo):
        file.parent.mkdir()
        shutil.copyfile(root / file.relative_to(repo), file)
    (repo / "MANIFEST.tsv").write_text(
        "kanshi/config\t~/.config/kanshi/config\tuser\tdisplay\n"
        "xdg-desktop-portal/niri-portals.conf\t~/.config/xdg-desktop-portal/niri-portals.conf\tuser\tportal\n"
    )
    for file in ("tools/check-sync.sh", "tool/mycfg-pkgs", "tool/mycfg-migrate"):
        target = repo / file
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(root / file, target)
    (repo / "packages").mkdir()
    (repo / "migrations").mkdir()
    (repo / "packages/official.txt").write_text("example-installed\n")
    base_display, base_portal = display.read_text(), portal.read_text()
    mode = lambda hertz: dict(width=2240, height=1400, refresh_rate=hertz)
    output = {"eDP-1": {"modes": [mode(60002), mode(60000)], "current_mode": 0, "vrr_enabled": True,
                        "logical": {"x": 0, "y": 0, "scale": 7 / 6, "transform": "Normal"}}}
    (tmp / "outputs.json").write_text(json.dumps(output))
    state = home / ".local/state/my_config/desktop"
    pending = state / "display-pending.json"

    def cli(*args, ok=True):
        result = subprocess.run([executable, *args], env=env, text=True, capture_output=True, timeout=14)
        payload = json.loads(result.stdout)
        assert (result.returncode == 0) == ok and payload["ok"] == ok, (args, payload, result.stderr)
        return payload

    def visual(*args, ok=True):
        current = cli("display-status")
        return cli("display-apply", current["revision"], *args, "--seconds=3", ok=ok)

    initial = cli("display-status")
    assert initial["active"] == "mobile" and initial["outputs"][0]["current"] == mode(60002)
    assert initial["outputs"][0]["vrr"] and len(initial["profiles"]) == 5
    args = ("mobile", "eDP-1", "on", "60000", "1.25", "--position=0,10")
    assert "至少" in visual("mobile", "eDP-1", "off", "60002", "1.166667", "--position=0,0", ok=False)["error"]
    assert display.read_text() == base_display and not pending.exists()
    passed("拒绝禁用档位最后一块屏幕，保持配置与定时器状态")

    change = visual(*args)
    assert "mode 2240x1400@60.000 scale 1.25 position 0,10" in display.read_text()
    assert display_repo.read_text() == base_display and pending.is_file()
    assert cli("display-status")["outputs"][0]["current"] == mode(60000)
    cli("display-confirm", change["id"])
    assert display_repo.read_text() == display.read_text() != base_display
    kept = cli("display-status")
    assert kept["can_restore"] and kept.get("pending") is None
    revert = cli("display-restore", kept["revision"], "--seconds=3")
    cli("display-confirm", revert["id"])
    assert display.read_text() == display_repo.read_text() == base_display
    passed("显示预览、实参验证、确认后同步与恢复上一份")

    change = visual(*args)
    cli("display-cancel", change["id"])
    assert display.read_text() == display_repo.read_text() == base_display
    change = visual(*args)
    # Wait without polling the status command. Only the independent mock scheduler
    # can trigger this rollback after the caller has already exited.
    eventually(lambda: not pending.exists())
    assert display.read_text() == display_repo.read_text() == base_display
    assert cli("display-status")["notice"]["message"].startswith("确认超时")
    change = visual(*args)
    expired = json.loads(pending.read_text())
    expired["deadline"] = time.time() - 1
    pending.write_text(json.dumps(expired))
    assert "确认超时" in cli("display-confirm", change["id"], ok=False)["error"]
    assert display.read_text() == display_repo.read_text() == base_display
    passed("取消和脱离调用方的到时定时器均恢复显示")

    for file in ("timer-failure", "reload-failure", "reload-ignored", "scale-shifted"):
        failure = tmp / file
        failure.touch()
        visual(*args, ok=False)
        failure.unlink(missing_ok=True)
        assert display.read_text() == display_repo.read_text() == base_display and not pending.exists()
    passed("定时器失败、kanshi 拒绝、合成器未应用均保持或恢复原配置")

    assert "已知模式" in visual("docked-dp2", "DP-2", "on", "144000", "1", "--position=0,0", ok=False)["error"]
    change = visual("docked-dp2", "DP-2", "on", "200000", "1.1", "--position=0,0")
    assert "等待对应外屏" in change["message"] and "output DP-2 enable scale 1.1" in display.read_text()
    cli("display-cancel", change["id"])
    assert display.read_text() == base_display
    passed("离线 DP 档可保存已知模式，未知刷新率拒绝且原档位完整")

    change = visual(*args)
    repo_edit = base_display + "# repo concurrently edited\n"
    display_repo.write_text(repo_edit)
    cli("display-confirm", change["id"], ok=False)
    assert display_repo.read_text() == repo_edit and display.read_text() == base_display
    display_repo.write_text(base_display)
    visual(*args)
    live_edit = display.read_text() + "# live concurrently edited\n"
    display.write_text(live_edit)
    eventually(lambda: not pending.exists())
    assert display.read_text() == live_edit and display_repo.read_text() == base_display
    assert cli("display-status")["notice"]["error"] and list(state.glob("display-recovery-*.json"))
    broken = base_display.replace("adaptive_sync", "invalid_directive")
    display.write_text(broken)
    display_repo.write_text(broken)
    assert cli("display-status")["config_error"]
    cli("display-apply", initial["revision"], *args, ok=False)
    assert display.read_text() == display_repo.read_text() == broken
    display.write_text(base_display)
    display_repo.write_text(base_display)
    passed("并发实机和仓库保存均被保留，损坏配置无法覆盖")

    outputs_path = tmp / "outputs.json"
    previous = state / "display-previous.json"
    commands = tmp / "commands"

    def reload_outputs(outputs):
        outputs_path.write_text(json.dumps(outputs))
        subprocess.run([bin_dir / "kanshictl", "reload"], env=env, check=True)

    external = {"modes": [dict(width=2560, height=1440, refresh_rate=200000)]}
    reload_outputs(output | {"DP-1": external})
    commands.write_text("")
    files = display.stat(), display_repo.stat()
    cycle = cli("display-cycle")
    assert (cycle["previous"], cycle["active"], cycle["changed"]) == ("docked-dp1", "docked-dp1-dual", True)
    assert [command for command in commands.read_text().splitlines() if command.startswith("kanshictl switch ")] == [
        "kanshictl switch docked-dp1-dual",
    ]
    status = cli("display-status")
    assert status["can_restore"] and "pending" not in status
    assert not pending.exists() and status["active"] == "docked-dp1-dual"
    assert next(item for item in status["outputs"] if item["name"] == "eDP-1")["logical"]["x"] == 2560
    assert cli("display-cycle")["active"] == "docked-dp1"
    assert [path.stat().st_ino for path in (display, display_repo)] == [item.st_ino for item in files]
    assert display.read_text() == display_repo.read_text() == base_display
    passed("DP-1 按文件顺序在外接屏和双屏之间循环，跳过缺失的 DP-2，保持两个配置文件")

    cli("display-restore", status["revision"], "--seconds=3")
    assert cli("display-status")["active"] == "docked-dp1-dual"
    assert "待确认" in cli("display-cycle", ok=False)["error"]
    eventually(lambda: not pending.exists())
    assert cli("display-status")["active"] == "docked-dp1"
    assert cli("display-status")["notice"]["message"].startswith("确认超时")
    restore = cli("display-restore", status["revision"], "--seconds=3")
    cli("display-confirm", restore["id"])
    assert cli("display-status")["active"] == "docked-dp1-dual"
    inactive = visual("docked-dp1", "DP-1", "on", "200000", "1.1", "--position=0,0")
    assert "切换到该档位时生效" in inactive["message"] and cli("display-status")["active"] == "docked-dp1-dual"
    cli("display-cancel", inactive["id"])
    edited = visual("docked-dp1-dual", "eDP-1", "on", "60002", "1.25", "--position=2560,0")
    assert cli("display-status")["active"] == "docked-dp1-dual"
    cli("display-cancel", edited["id"])
    assert cli("display-status")["active"] == "docked-dp1-dual"
    passed("恢复上一份使用原有确认与超时回退，正在预览时挡住快捷键，编辑和取消保留手选档位")

    saved = previous.read_bytes()
    for marker in ("timer-failure", "switch-failure", "switch-ignored", "scale-shifted"):
        failure = tmp / marker
        failure.touch()
        cli("display-cycle", ok=False)
        failure.unlink(missing_ok=True)
        assert cli("display-status")["active"] == "docked-dp1-dual" and not pending.exists()
        assert previous.read_bytes() == saved and display.read_text() == display_repo.read_text() == base_display
    with ThreadPoolExecutor(max_workers=2) as pool:
        changes = list(pool.map(lambda _: cli("display-cycle")["active"], range(2)))
    assert set(changes) == {"docked-dp1-dual", "docked-dp1"} and cli("display-status")["active"] == "docked-dp1-dual"
    passed("显示切换串行执行，定时器或后端失败保留原档位和恢复记录")

    reload_outputs(output)
    assert cli("display-cycle")["changed"] is False and not cli("display-status")["can_restore"]
    outputs_path.write_text(json.dumps(output | {"DP-3": external}))
    assert "没有可用" in cli("display-cycle", ok=False)["error"]
    outputs_path.write_text(json.dumps({"eDP-1": output["eDP-1"] | {"modes": [mode(50000)]}}))
    assert "没有可用" in cli("display-cycle", ok=False)["error"]
    assert display.read_text() == display_repo.read_text() == base_display and not pending.exists()
    reload_outputs(output)
    passed("拔掉外接后只剩内屏，额外连接或无可用模式时拒绝切换")

    sys.path.insert(0, str(root / "local/lib/mycfg-desktop"))
    from storage import Problem, exchange, write_if
    race = tmp / "race"
    race.write_text("original")
    calls = []
    def overlapping_swap(staged, target):
        if not calls:
            target.write_text("other editor")
        calls.append(target)
        return exchange(staged, target)
    with patch("storage.exchange", overlapping_swap):
        try:
            write_if(race, "original", "candidate")
        except Problem:
            assert race.read_text() == "other editor"
        else:
            raise AssertionError("last-moment replacement should report a conflict")
    passed("模拟比较后、交换前的竞态，保留抢先落地的修改")

    descriptors = tmp / "portals"
    descriptors.mkdir()
    portal_descriptors = {}
    for name, interfaces in {"gtk": ("FileChooser",), "gnome": ("FileChooser", "ScreenCast"),
                             "niri": ("ScreenCast",), "wlr": ("ScreenCast",)}.items():
        qualified = ";".join(f"org.freedesktop.impl.portal.{item}" for item in interfaces)
        portal_descriptors[name] = (
            f"[portal]\nDBusName=org.freedesktop.impl.portal.desktop.{name}\nInterfaces={qualified};\n")
        (descriptors / f"{name}.portal").write_text(portal_descriptors[name])
    (tmp / "portal-start").write_text(str(portal.stat().st_mtime_ns // 1000 - 100000000))
    p = cli("portal-status")
    assert p["casts"] == 1 and p["requests"] and p["sessions"] and p["pending"]
    screen = next(item for item in p["interfaces"] if item["name"] == "ScreenCast")
    assert screen["configured"] == "niri;gnome;" and screen["available"] == ["gnome", "niri", "wlr"]
    assert screen["presets"] == [
        {"id": "niri-priority", "label": "Niri 优先，GNOME 后备", "sequence": "niri;gnome;",
         "missing": [], "available": True},
        {"id": "gnome-only", "label": "仅 GNOME", "sequence": "gnome;", "missing": [], "available": True},
    ]
    (descriptors / "niri.portal").unlink()
    missing = next(item for item in cli("portal-status")["interfaces"] if item["name"] == "ScreenCast")
    assert missing["configured"] == "niri;gnome;" and missing["available"] == ["gnome", "wlr"]
    assert missing["presets"][0]["available"] is False and missing["presets"][0]["missing"] == ["niri"]
    cli("portal-set", p["revision"], "ScreenCast", "niri", ok=False)
    cli("portal-set", p["revision"], "ScreenCast", "niri-priority", ok=False)
    assert portal.read_text() == base_portal
    cli("portal-set", p["revision"], "FileChooser", "wlr", ok=False)
    assert portal.read_text() == base_portal
    (descriptors / "niri.portal").write_text(portal_descriptors["niri"])

    cli("portal-set", p["revision"], "ScreenCast", "gnome-only")
    with_gnome = base_portal.replace("ScreenCast=niri;gnome;", "ScreenCast=gnome;")
    assert portal.read_text() == portal_repo.read_text() == with_gnome
    cli("portal-set", cli("portal-status")["revision"], "ScreenCast", "niri-priority")
    assert portal.read_text() == portal_repo.read_text() == base_portal
    cli("portal-restore", cli("portal-status")["revision"])
    assert portal.read_text() == portal_repo.read_text() == with_gnome
    cli("portal-set", cli("portal-status")["revision"], "ScreenCast", "niri")
    with_niri = base_portal.replace("ScreenCast=niri;gnome;", "ScreenCast=niri;")
    assert portal.read_text() == portal_repo.read_text() == with_niri
    cli("portal-set", cli("portal-status")["revision"], "ScreenCast", "niri-priority")
    assert portal.read_text() == portal_repo.read_text() == base_portal
    passed("ScreenCast 预设保留完整顺序，gnome-only 后回到 niri;gnome;，旧 niri; 也可恢复预设")

    cli("portal-set", p["revision"], "ScreenCast", "gnome")
    assert portal.read_text() == portal_repo.read_text() == with_gnome
    cli("portal-restore", cli("portal-status")["revision"])
    assert portal.read_text() == portal_repo.read_text() == base_portal
    assert "待 Portal" in cli("portal-set", p["revision"], "ScreenCast", "wlr")["message"]
    p = cli("portal-status")
    with_wlr = base_portal.replace("ScreenCast=niri;gnome;", "ScreenCast=wlr;")
    assert portal.read_text() == portal_repo.read_text() == with_wlr
    cli("portal-set", p["revision"], "FileChooser", "gnome")
    assert portal.read_text() == with_wlr.replace("FileChooser=gtk;", "FileChooser=gnome;")
    cli("portal-restore", cli("portal-status")["revision"])
    assert portal.read_text() == portal_repo.read_text() == with_wlr
    (tmp / "portal-start").write_text(str(time.time_ns() // 1000 + 100000000))
    restarted = cli("portal-status")
    assert restarted["restart_since_save"] and not restarted["pending"]
    assert "systemctl " not in (tmp / "commands").read_text()
    (tmp / "portal-stopped").touch()
    stopped = cli("portal-status")
    assert stopped["running"] is False and stopped["restart_since_save"] is False and stopped["requests"] is None
    passed("Portal 两个接口独立、回退保留其他键、活动共享时只保存待生效")

    interrupted = state / "portal-pending.json"
    partial = with_wlr.replace("FileChooser=gtk;", "FileChooser=gnome;")
    interrupted.write_text(json.dumps({"repo": str(repo), "before": with_wlr, "after": partial}))
    portal.write_text(partial)
    other = with_wlr + "# user changed portal during save\n"
    portal_repo.write_text(other)
    assert "并发修改已保留" in cli("portal-status")["notice"]
    assert portal.read_text() == with_wlr and portal_repo.read_text() == other and not interrupted.exists()
    broken_portal = with_wlr + "[preferred]\n"
    portal.write_text(broken_portal)
    portal_repo.write_text(broken_portal)
    cli("portal-set", p["revision"], "FileChooser", "gnome", ok=False)
    assert portal.read_text() == portal_repo.read_text() == broken_portal
    portal.write_text(with_wlr)
    portal_repo.write_text(with_wlr)
    passed("恢复中断的 Portal 写入并保留并发编辑，损坏配置无法覆盖")

    mime_defaults(tmp, home, env, cli)

    checks = {check["name"]: check for check in cli("maintenance")["checks"]}
    assert checks["工作区"]["state"] == "ok" and str(repo) in checks["工作区"]["text"]
    assert all(check["state"] == "ok" for check in checks.values())
    (repo / "packages/official.txt").write_text("example-missing\n")
    (repo / "migrations/001-example.sh").write_text("exit 99\n")
    display.write_text(base_display + "# drift\n")
    checks = {check["name"]: check for check in cli("maintenance")["checks"]}
    assert checks["工作区"]["state"] == "ok"
    assert all(checks[name]["state"] == "attention" for name in (
        "同步检查", "软件包", "迁移", "kanshi/config"))
    assert "example-missing" in checks["软件包"]["text"] and "001-example.sh" in checks["迁移"]["text"]
    assert "+# drift" in checks["kanshi/config"]["text"]
    (tmp / "pacman-failure").touch()
    assert {check["name"]: check for check in cli("maintenance")["checks"]}["软件包"]["state"] == "error"
    passed("维护复用既有检查，区分缺包、漂移、待迁移和工具错误")


with tempfile.TemporaryDirectory(prefix="mycfg-desktop-test.") as directory:
    main(Path(directory))
