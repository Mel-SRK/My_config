import configparser
import json
import os
from pathlib import Path
import re
from shutil import which

from storage import DISPLAY, PORTAL, Problem, diff, paired, read, revision, run, save_pair, write_if


PORTAL_PREVIOUS = "portal-previous.json"
PORTAL_PENDING = "portal-pending.json"
PORTAL_INTERFACES = ("FileChooser", "ScreenCast")
PORTAL_PRESETS = {
    "ScreenCast": (
        {"id": "niri-priority", "label": "Niri 优先，GNOME 后备", "order": ("niri", "gnome")},
        {"id": "gnome-only", "label": "仅 GNOME", "order": ("gnome",)},
    ),
}
PREFIX = "org.freedesktop.impl.portal."
PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
MIME_TYPES = {
    "application/pdf": "PDF 文档",
    "image/png": "PNG 图片",
    "text/plain": "纯文本",
    "text/html": "网页链接与 HTML",
    "inode/directory": "目录",
    "x-scheme-handler/mailto": "邮件链接",
}
MIME_GROUP = {
    "text/html": ("text/html", "x-scheme-handler/http", "x-scheme-handler/https"),
}
MIME_DEFAULT_APPS = {
    "text/html": "google-chrome.desktop",
    "x-scheme-handler/http": "google-chrome.desktop",
    "x-scheme-handler/https": "google-chrome.desktop",
    "inode/directory": "org.gnome.Nautilus.desktop",
    "x-scheme-handler/mailto": "org.mozilla.Thunderbird.desktop",
}


def ini(text):
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",), default_section="")
    parser.optionxform = str
    parser.read_string(text)
    return parser


def desktop_ini(text):
    # 第三方 .desktop 可能重复普通字段（例如 Chrome 的 StartupWMClass）。
    # 这里只读索引，取最后一个值即可；Portal/MIME 配置仍走上面的严格解析。
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",), default_section="",
                                       strict=False)
    parser.optionxform = str
    parser.read_string(text)
    return parser


def set_key(text, section, key, value):
    old = ini(text)
    previous = old.get(section, key, fallback=None)
    if previous == value:
        return text
    if previous is not None and "\n" in previous:
        raise Problem(f"{key} 含多行参数，请从终端编辑")
    lines = text.splitlines(keepends=True)
    newline = "\r\n" if "\r\n" in text else "\n"
    headers = [(index, match[1]) for index, line in enumerate(lines)
               if (match := re.match(r"^\s*\[([^\]]+)\]", line))]
    start = next((index for index, group in headers if group == section), None)
    if start is None:
        if old.has_section(section):
            raise Problem(f"无法定位 {section}")
        if lines and not text.endswith("\n"):
            lines[-1] += newline
        lines.extend((f"[{section}]{newline}", f"{key}={value}{newline}"))
    else:
        end = next((index for index, _ in headers if index > start), len(lines))
        pattern = re.compile(rf"^(\s*{re.escape(key)}\s*=\s*)")
        for index in range(start + 1, end):
            if (match := pattern.match(lines[index].rstrip("\r\n"))) is not None:
                ending = newline if lines[index].endswith("\n") else ""
                lines[index] = f"{match[1]}{value}{ending}"
                break
        else:
            index = end
            if previous is not None:
                raise Problem(f"无法定位 {section} 中的 {key}")
            if not lines[index - 1].endswith("\n"):
                lines[index - 1] += newline
            lines.insert(index, f"{key}={value}{newline}")
    candidate = "".join(lines)
    check = ini(candidate)
    if check.get(section, key) != value:
        raise Problem(f"无法安全更新 {key}")
    for group in old.sections():
        if any(check.get(group, name, fallback=None) != item
               for name, item in old.items(group) if (group, name) != (section, key)):
            raise Problem(f"修改影响了 {group} 中的其他配置")
    return candidate


def available_portals():
    root = Path(os.environ.get("XDG_DESKTOP_PORTAL_DIR", "/usr/share/xdg-desktop-portal/portals"))
    providers = {interface: [] for interface in PORTAL_INTERFACES}
    errors = []
    for file in sorted(root.glob("*.portal")):
        try:
            descriptor = ini(file.read_text(encoding="utf-8"))
        except (OSError, ValueError, configparser.Error) as error:
            errors.append(f"{file.name}：{error}")
            continue
        if not descriptor.get("portal", "DBusName", fallback=""):
            continue
        interfaces = descriptor.get("portal", "Interfaces", fallback="").split(";")
        for interface in providers:
            if PREFIX + interface in interfaces:
                providers[interface].append(file.stem)
    return providers, errors


def configured_portal(text):
    parsed = ini(text)
    if not parsed.has_section("preferred"):
        raise Problem("niri-portals.conf 缺少 [preferred]")
    return parsed["preferred"]


def portal_presets(interface, providers):
    presets = []
    for preset in PORTAL_PRESETS.get(interface, ()):
        missing = [backend for backend in preset["order"] if backend not in providers[interface]]
        presets.append({
            "id": preset["id"], "label": preset["label"],
            "sequence": ";".join(preset["order"]) + ";",
            "missing": missing, "available": not missing,
        })
    return presets


def settle_portal(workspace):
    record = workspace.load(PORTAL_PENDING)
    if record is None:
        return None
    if record["repo"] != str(workspace.repo):
        raise Problem(f"未完成的 Portal 修改来自另一 My_config 工作区（{record['repo']}）；"
                      "请用该检出或设置 MYCONFIG_REPO 后处理，未改动当前工作区")
    live, source, current, repo = paired(workspace, PORTAL)
    before, after = record["before"], record["after"]
    notice = None
    if current == repo == after:
        workspace.save(PORTAL_PREVIOUS, {
            "repo": record["repo"], "before": before, "after": revision(after),
        })
    else:
        for path, contents in ((live, current), (source, repo)):
            if contents == after:
                write_if(path, after, before)
        notice = "已清理未完成的 Portal 修改"
        if any(contents not in (before, after) for contents in (current, repo)):
            notice += "，并发修改已保留，请检查维护页中的差异"
    (workspace.state / PORTAL_PENDING).unlink()
    return notice


def portal_runtime(saved_ns):
    def bus(*args):
        return run("busctl", "--user", "--no-pager", "--auto-start=no", "--timeout=1s",
                   *args, timeout=1.5).stdout.strip()

    def daemon(method, name):
        return bus("call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", method, "s", name)

    result = {"running": None, "restart_since_save": None, "requests": None, "sessions": None, "casts": None}
    try:
        casts = json.loads(run("niri", "msg", "--json", "casts", timeout=2).stdout)
        result["casts"] = len(casts) if isinstance(casts, list) else None
    except (Problem, ValueError):
        pass
    try:
        present = daemon("NameHasOwner", PORTAL_BUS)
        if present == "b false":
            return result | {"running": False, "restart_since_save": False}
        match = re.fullmatch(r's "(:[0-9]+\.[0-9]+)"', daemon("GetNameOwner", PORTAL_BUS))
        if not match:
            return result
        owner = match[1]
        result["running"] = True
        try:
            paths = bus("--list", "tree", owner).splitlines()
            result["requests"] = any(path.startswith(PORTAL_PATH + "/request/") for path in paths)
            result["sessions"] = any(path.startswith(PORTAL_PATH + "/session/") for path in paths)
        except Problem:
            pass

        pid = daemon("GetConnectionUnixProcessID", owner)
        unit = bus("get-property", "org.freedesktop.systemd1",
                   "/org/freedesktop/systemd1/unit/xdg_2ddesktop_2dportal_2eservice",
                   "org.freedesktop.systemd1.Service", "ExecMainPID", "ExecMainStartTimestamp").splitlines()
        started = next((line[2:] for line in unit if line.startswith("t ")), "0")
        if pid.startswith("u ") and pid in unit and int(started):
            result["restart_since_save"] = int(started) * 1000 >= saved_ns
    except (Problem, ValueError):
        pass  # These observations may be unavailable or stale. Saving always defers activation.
    return result


def portal_status(workspace):
    providers, errors = available_portals()
    with workspace.locked():
        notice = settle_portal(workspace)
        live, _, current, repo = paired(workspace, PORTAL)
        chosen = configured_portal(current)
        previous = workspace.load(PORTAL_PREVIOUS)
        saved_ns = live.stat().st_mtime_ns
    current_revision = revision(current)
    saved_by_panel = bool(previous and previous["repo"] == str(workspace.repo)
                          and previous["after"] == current_revision)
    runtime = portal_runtime(saved_ns)
    restarted = runtime["restart_since_save"]
    return {
        "interfaces": [
            {"name": interface, "configured": chosen.get(PREFIX + interface, ""),
             "available": providers[interface],
             "presets": portal_presets(interface, providers)}
            for interface in PORTAL_INTERFACES
        ],
        "default": chosen.get("default", ""),
        "revision": current_revision, "synced": current == repo,
        "can_restore": saved_by_panel and current == repo,
        "pending": restarted is False or (restarted is None and saved_by_panel),
        "notice": notice,
        "provider_errors": errors,
        **runtime,
    }


def portal_change(workspace, args, restore=False):
    with workspace.locked():
        settle_portal(workspace)
        live, source, before, _ = paired(workspace, PORTAL, args.revision)
        configured_portal(before)
        if restore:
            previous = workspace.load(PORTAL_PREVIOUS)
            if not previous or previous["repo"] != str(workspace.repo) or previous["after"] != args.revision:
                raise Problem("Portal 当前版本没有可安全恢复的上一份")
            after = previous["before"]
            configured_portal(after)
        else:
            providers, _ = available_portals()
            preset = next((item for item in portal_presets(args.interface, providers)
                           if item["id"] == args.backend), None)
            if preset is not None:
                if preset["missing"]:
                    raise Problem(
                        f"{'、'.join(preset['missing'])} 未安装或未声明 {args.interface}，不能选择{preset['label']}")
                sequence = preset["sequence"]
            else:
                if args.backend not in providers[args.interface]:
                    raise Problem(f"{args.backend} 未安装或未声明 {args.interface}")
                sequence = args.backend + ";"
            after = set_key(before, "preferred", PREFIX + args.interface, sequence)
        if after == before:
            raise Problem("Portal 路由没有变化")
        workspace.save(PORTAL_PENDING, {
            "repo": str(workspace.repo), "before": before, "after": after,
        })
        try:
            save_pair(live, source, before, after)
        except (OSError, ValueError, Problem) as error:
            try:
                settle_portal(workspace)
            except (OSError, ValueError, Problem) as recovery:
                raise Problem(f"{error}；回退记录：{workspace.state / PORTAL_PENDING}；{recovery}") from error
            raise
        notice = settle_portal(workspace)
        if notice:
            raise Problem(notice)
        return {"pending": True, "message": "配置已保存，待 Portal 前端下次启动，应用交互待验证"}


def mime_keys(mime):
    return MIME_GROUP.get(mime, (mime,))


def desktop_names():
    return [name for name in os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
            if re.fullmatch(r"[a-z0-9_-]+", name)]


def mime_locations(workspace):
    location = Path(os.environ.get("XDG_CONFIG_HOME") or workspace.home / ".config")
    scoped = []
    for desktop in desktop_names():
        path = location / f"{desktop}-mimeapps.list"
        if path not in scoped and path.exists():
            scoped.append(path)
    return scoped, location / "mimeapps.list"


def mime_file(workspace):
    scoped, generic = mime_locations(workspace)
    return scoped[0] if scoped else generic


def mime_data_applications(workspace):
    return Path(os.environ.get("XDG_DATA_HOME") or workspace.home / ".local/share") / "applications"


def mime_user_default_files(workspace):
    # 只认用户级配置：XDG_CONFIG_HOME 的当前桌面/通用文件，以及
    # XDG_DATA_HOME/applications 的旧位置。系统目录和 mimeinfo.cache 只是回退。
    scoped, generic = mime_locations(workspace)
    applications = mime_data_applications(workspace)
    files = [*scoped, generic]
    files.extend(applications / f"{desktop}-mimeapps.list" for desktop in desktop_names())
    files.extend((applications / "mimeapps.list", applications / "defaults.list"))
    return list(dict.fromkeys(files))


def application_index(workspace):
    entries = {}
    data = Path(os.environ.get("XDG_DATA_HOME") or workspace.home / ".local/share")
    directories = [data, *(Path(part) for part in
                            (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if part)]
    seen = set()
    for directory in directories:
        applications = directory / "applications"
        for file in sorted(applications.rglob("*.desktop")):
            app_id = str(file.relative_to(applications)).replace("/", "-")
            if app_id in seen or not re.fullmatch(r"[\w.+-]+\.desktop", app_id):
                continue
            seen.add(app_id)
            try:
                metadata = desktop_ini(file.read_text(encoding="utf-8"))["Desktop Entry"]
                if metadata.get("Type") != "Application" or metadata.get("Hidden") == "true":
                    continue
                if metadata.get("TryExec") and not which(metadata["TryExec"]):
                    continue
                entries[app_id] = {
                    "name": metadata.get("Name[zh_CN]", metadata.get("Name", app_id)),
                    "types": set(metadata.get("MimeType", "").split(";")),
                    "exec": " ".join(metadata.get("Exec", "").split()),
                    "no_display": metadata.get("NoDisplay", "").strip().lower() == "true",
                }
            except (OSError, UnicodeError, ValueError, configparser.Error, KeyError):
                continue
    return entries


def mime_apps(workspace, entries=None):
    entries = application_index(workspace) if entries is None else entries
    matches = {}
    for mime in MIME_TYPES:
        wanted = set(mime_keys(mime))
        candidates = [(app, item) for app, item in entries.items() if wanted <= item["types"]]
        # 像 com.google.Chrome.desktop 这样同 Name/Exec 且标了 NoDisplay=true 的 Portal 别名，
        # 在已有对应可见入口时不再重复列进下拉框；独立的 NoDisplay 处理程序（如 Okular）保留。
        visible = {(item["name"], item["exec"]) for _, item in candidates
                   if not item["no_display"] and item["exec"]}
        matches[mime] = {
            app: item["name"]
            for app, item in candidates
            if not (item["no_display"] and item["exec"] and (item["name"], item["exec"]) in visible)
        }
    return matches


def mime_default(mime):
    return run("xdg-mime", "query", "default", mime).stdout.strip()


def mime_status(workspace):
    target = mime_file(workspace)
    text = read(target, missing=True)
    if text is not None:
        ini(text)
    entries = application_index(workspace)
    options = mime_apps(workspace, entries)
    types = []
    for mime, label in MIME_TYPES.items():
        currents = [{"mime": key, "current": mime_default(key)} for key in mime_keys(mime)]
        available = dict(options[mime])
        current = currents[0]["current"]
        if current and current not in available and current in entries:
            available[current] = entries[current]["name"]
        types.append({
            "name": mime, "label": label, "current": current,
            "currents": currents,
            "available": [{"id": app, "label": name} for app, name in available.items()],
        })
    return {"revision": f"{target.name}:{revision(text)}", "file": str(target), "types": types}


def mime_change(workspace, args):
    if args.app not in mime_apps(workspace)[args.mime]:
        raise Problem("该程序未安装或未声明支持此文件类型")
    keys = mime_keys(args.mime)
    with workspace.locked():
        target = mime_file(workspace)
        before = read(target, missing=True)
        if f"{target.name}:{revision(before)}" != args.revision:
            raise Problem("默认应用文件有新的修改，请刷新")
        currents = {key: mime_default(key) for key in keys}
        if all(current == args.app for current in currents.values()):
            return {"message": "此程序已经是默认应用"}
        after = before or ""
        for key in keys:
            existing = ini(after).get("Default Applications", key, fallback="")
            fallbacks = [app for app in dict.fromkeys([*existing.split(";"), currents[key]]) if app and app != args.app]
            after = set_key(after, "Default Applications", key, ";".join([args.app, *fallbacks]) + ";")
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if(target, before, after)
        try:
            for key in keys:
                if mime_default(key) != args.app:
                    raise Problem(f"另一个 MIME 配置覆盖了 {key} 的选择")
        except (OSError, ValueError, Problem):
            write_if(target, after, before)
            raise
        return {"message": f"当前默认应用已验证为 {args.app}"}


def mime_explicit_defaults(workspace):
    explicit = {}
    for path in mime_user_default_files(workspace):
        text = read(path, missing=True)
        if text is None:
            continue
        parsed = ini(text)
        if parsed.has_section("Default Applications"):
            for name, value in parsed["Default Applications"].items():
                explicit.setdefault(name.lower(), value)
    return explicit


def mime_reported_default(mime, fallback):
    try:
        return mime_default(mime) or fallback
    except Problem:
        return fallback


def mime_defaults_plan(workspace):
    entries = application_index(workspace)
    target = mime_file(workspace)
    before = read(target, missing=True)
    if before is not None:
        ini(before)
    explicit = mime_explicit_defaults(workspace)
    after = before or ""
    changes, kept, skipped = [], [], []
    for mime, app in MIME_DEFAULT_APPS.items():
        if mime in explicit:
            fallback = next((item.strip() for item in explicit[mime].split(";") if item.strip()), "")
            kept.append({"mime": mime, "app": mime_reported_default(mime, fallback)})
            continue
        candidate = entries.get(app)
        if candidate is None:
            skipped.append({"mime": mime, "app": app, "reason": "候选未安装"})
            continue
        if mime not in candidate["types"]:
            skipped.append({"mime": mime, "app": app, "reason": f"{app} 未声明 {mime}"})
            continue
        after = set_key(after, "Default Applications", mime, app + ";")
        changes.append({"mime": mime, "app": app})
    return target, before, after, changes, kept, skipped


def mime_defaults(workspace, apply=False):
    if not apply:
        target, _, _, changes, kept, skipped = mime_defaults_plan(workspace)
        return {"file": str(target), "changes": changes, "kept": kept, "skipped": skipped, "applied": False}
    with workspace.locked():
        target, before, after, changes, kept, skipped = mime_defaults_plan(workspace)
        if changes:
            target.parent.mkdir(parents=True, exist_ok=True)
            write_if(target, before, after)
            try:
                for change in changes:
                    if mime_default(change["mime"]) != change["app"]:
                        raise Problem(f"另一个 MIME 配置覆盖了 {change['mime']} 的默认应用")
            except (OSError, ValueError, Problem):
                write_if(target, after, before)
                raise
        return {"file": str(target), "changes": changes, "kept": kept, "skipped": skipped,
                "applied": bool(changes)}


def describe_mime_defaults(result):
    if result["changes"]:
        verb = "已补齐" if result["applied"] else "将补齐"
        lines = [f"MIME 默认应用：{verb} " + "；".join(f"{item['mime']}={item['app']}"
                                                    for item in result["changes"])]
    else:
        lines = ["MIME 默认应用：无需变更"]
    if result["kept"]:
        lines.append("已有用户选择，保留：" + "、".join(item["mime"] for item in result["kept"]))
    for item in result["skipped"]:
        lines.append(f"跳过 {item['mime']}：{item['reason']}")
    return "\n".join(lines)


def maintenance(workspace):
    binding = workspace.binding()
    target = "\n".join(filter(None, (
        f"写入目标：{binding['repo']}",
        f"来源：{binding['source']}",
        f"安装记录：{binding['record']}" if binding["source"].startswith("安装记录") else None,
        binding["error"],
    )))
    workspace_check = dict(name="工作区", state="ok" if binding["valid"] else "error", code=0, text=target)
    if not binding["valid"]:
        return {"checks": [workspace_check]}
    checks = [
        ("同步检查", ("tools/check-sync.sh",)),
        ("软件包", ("tool/mycfg-pkgs", "check")),
        ("迁移", ("tool/mycfg-migrate", "list")),
    ]
    workspace.paths(DISPLAY)
    result = [workspace_check]
    for label, (script, *args) in checks:
        try:
            proc = run(str(workspace.repo / script), *args, check=False)
            code, out, error = proc.returncode, proc.stdout.strip(), proc.stderr.strip()
            state = "ok" if code == 0 and not error else "error"
            if label == "迁移" and not error:
                if code == 3 and not out:
                    state, out = "ok", "没有待迁移项"
                elif code == 0 and out:
                    state = "attention"
            if code == 1 and not error:
                if (label == "同步检查" and re.search(r"^一致 \d+ / 有差异 \d+ / 实机缺失 \d+$", out, re.M)
                        or label == "软件包" and re.search(r"^包：缺 [1-9]\d*，", out, re.M)):
                    state = "attention"
            if label == "同步检查":
                out = "\n".join(line for line in out.splitlines() if not line.startswith("same "))
            text = "\n".join(filter(None, (out, error)))
            if state == "error" and not text:
                text = f"{script} 退出 {code}"
            result.append(dict(name=label, state=state, code=code, text=text))
        except Problem as error:
            result.append(dict(name=label, state="error", text=str(error)))
    for name in (DISPLAY, PORTAL):
        try:
            _, _, live, source = paired(workspace, name)
            if live != source:
                result.append(dict(name=name, state="attention", text=diff(live, source, name)))
        except (OSError, ValueError, Problem) as error:
            result.append(dict(name=name, state="error", text=str(error)))
    return {"checks": result}
