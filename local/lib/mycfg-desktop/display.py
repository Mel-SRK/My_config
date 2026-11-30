import json
import os
import re
import sys
import time
from uuid import uuid4

from kanshi_config import KanshiConfig, logical_scale
from storage import DISPLAY, Problem, paired, read, revision, run, write_if


PENDING = "display-pending.json"
PREVIOUS = "display-previous.json"
NOTICE = "display-notice.json"
IPC_TIMEOUT = 2
PREVIEW_SECONDS = 20


def connected():
    outputs = json.loads(run("niri", "msg", "--json", "outputs", timeout=IPC_TIMEOUT).stdout)
    if not isinstance(outputs, dict):
        raise Problem("Niri 返回了无法识别的输出数据")
    for name, output in outputs.items():
        modes = output.get("modes") if isinstance(output, dict) else None
        if not isinstance(modes, list) or not all(
            isinstance(mode, dict) and all(type(mode.get(key)) is int for key in ("width", "height", "refresh_rate"))
            for mode in modes
        ):
            raise Problem(f"Niri 未返回 {name} 的有效模式")
        index, logical = output.get("current_mode"), output.get("logical")
        if index is not None and (
            type(index) is not int or not 0 <= index < len(modes) or not isinstance(logical, dict)
            or not all(type(logical.get(axis)) is int for axis in ("x", "y"))
            or type(logical.get("scale")) not in (int, float) or not 0 < logical["scale"] <= 10
            or not isinstance(logical.get("transform"), str)
        ):
            raise Problem(f"Niri 未返回 {name} 的有效当前参数")
    return outputs


def active_profile():
    match = re.search(r"^Current profile: (.+)$", run("kanshictl", "status", timeout=IPC_TIMEOUT).stdout, re.M)
    if not match:
        raise Problem("无法识别 kanshictl 的当前档位")
    return match[1]


def show_outputs(outputs):
    result = []
    for name, data in sorted(outputs.items()):
        index = data.get("current_mode")
        logical = data.get("logical") or {}
        current = data["modes"][index] if type(index) is int and 0 <= index < len(data["modes"]) else None
        result.append(dict(name=name, current=current, logical=logical, vrr=data.get("vrr_enabled", False)))
    return result


def matching_profile(config, outputs, preferred=None):
    matches = config.matching(outputs)
    if preferred in matches:
        return preferred
    if matches:
        return matches[0]
    raise Problem(f"当前连接的输出没有匹配档位（{', '.join(outputs) or '无输出'}）")


def mode_distance(config, profile, wanted, outputs):
    rates = config.rates(profile, wanted["name"], outputs)
    return min((abs(rate - wanted["refresh"]) for rate in rates), default=50)


def unavailable_modes(config, profile, outputs):
    for name in outputs:
        wanted = config.effective(profile, name)
        if wanted["enabled"] and mode_distance(config, profile, wanted, outputs) >= 50:
            yield name


def check_modes(config, profile, outputs):
    missing = list(unavailable_modes(config, profile, outputs))
    if missing:
        raise Problem(f"{profile} 中 {', '.join(missing)} 的模式目前不可用")


def verify(config, target=None):
    # kanshi's protocol success alone does not mean that Niri applied the requested mode.
    deadline = time.monotonic() + 1.5
    while True:
        outputs = connected()
        current = active_profile()
        profile = matching_profile(config, outputs, target or current)
        if target is not None and target != profile:
            raise Problem(f"{target} 与当前连接不匹配")
        mismatches = [] if current == profile else [f"kanshi 当前档位是 {current}"]
        for live in show_outputs(outputs):
            wanted = config.effective(profile, live["name"])
            mode, logical = live["current"], live["logical"]
            if not wanted["enabled"]:
                if mode is not None:
                    mismatches.append(f'{live["name"]} 未关闭')
                continue
            distance = mode_distance(config, profile, wanted, outputs)
            if mode is None or (
                (mode.get("width"), mode.get("height")) != (wanted["width"], wanted["height"])
                or distance >= 50
                or abs(mode["refresh_rate"] - wanted["refresh"]) != distance
                or abs(logical["scale"] - logical_scale(wanted["scale"])) > 1e-6
                or (logical.get("x"), logical.get("y")) != (wanted["x"], wanted["y"])
                or logical["transform"].lower().replace("_", "").replace("-", "") !=
                    wanted["transform"].replace("-", "")
                or (wanted["vrr"] is not None and live["vrr"] != wanted["vrr"])
            ):
                mismatches.append(f'{live["name"]} 的实际参数与档位不同')
        if not mismatches:
            return profile
        if time.monotonic() >= deadline:
            raise Problem("；".join(mismatches))
        time.sleep(0.1)


def switch_display(config, profile):
    run("kanshictl", "switch", profile, timeout=IPC_TIMEOUT)
    return verify(config, profile)


def reload_display(config, preferred=None):
    run("kanshictl", "reload", timeout=IPC_TIMEOUT)
    if preferred is not None and preferred in config.matching(connected()) and active_profile() != preferred:
        return switch_display(config, preferred)
    return verify(config)


def backup(workspace, record):
    previous = {
        "repo": record["repo"],
        "before": record["before"],
        "after": revision(record["after"]),
    }
    if "after_profile" in record:
        previous.update(before_profile=record["before_profile"], after_profile=record["after_profile"])
    workspace.save(PREVIOUS, previous)


def kept_message(record):
    if "after_profile" in record:
        return f"已切换显示档位至 {record['after_profile']}"
    return "已保留显示设置并同步至 My_config"


def finish(workspace, message, error=False):
    workspace.save(NOTICE, {"message": message, "error": error})
    (workspace.state / PENDING).unlink(missing_ok=True)
    return {"message": message}


def recover(workspace, record, reason):
    live, source = workspace.paths(DISPLAY)
    if str(workspace.repo) != record["repo"]:
        raise Problem(f"这次预览来自另一 My_config 工作区（{record['repo']}）；"
                      "请用该检出或设置 MYCONFIG_REPO 后恢复，未改动当前工作区")
    before, after = record["before"], record["after"]
    conflicts = []
    if record.get("confirming"):
        try:
            if read(source) == after:
                if read(live, missing=True) == after:
                    # Confirmation finished both writes before its process exited.
                    backup(workspace, record)
                    return finish(workspace, kept_message(record))
                if before != after:
                    write_if(source, after, before)
        except (OSError, ValueError, Problem) as error:
            conflicts.append(str(error))
    try:
        current = read(live)
        if current == after:
            write_if(live, after, before)
        elif current != before:
            raise Problem(f"{live} 有新的修改，原配置留在恢复记录中")
    except (OSError, ValueError, Problem) as error:
        conflicts.append(str(error))
    else:
        try:
            reload_display(KanshiConfig(before), record.get("before_profile"))
        except (OSError, ValueError, Problem) as error:
            conflicts.append(f"重新应用之前的显示档位失败：{error}")
    if conflicts:
        recovery = f"display-recovery-{record['id']}.json"
        workspace.save(recovery, record)
        message = f"{reason}。回退遇到问题：{'；'.join(conflicts)}。恢复记录：{workspace.state / recovery}"
        finish(workspace, message, error=True)
        raise Problem(message)
    return finish(workspace, f"{reason}。已恢复之前的显示设置")


def restorable(previous, workspace, revision_id, config, outputs, active):
    if not previous or previous["repo"] != str(workspace.repo) or previous["after"] != revision_id:
        return False
    if "after_profile" not in previous:
        return True
    target = previous["before_profile"]
    return active == previous["after_profile"] and target in config.matching(outputs) and not any(
        unavailable_modes(config, target, outputs)
    )


def status(workspace):
    result = {"profiles": [], "outputs": [], "usable": False}
    with workspace.locked():
        pending = workspace.load(PENDING)
        if pending and pending["repo"] == str(workspace.repo) and time.time() > pending["deadline"] + 1:
            try:
                recover(workspace, pending, "确认超时")
            except Problem:
                pass  # Recovery reports its durable notice below.
            pending = workspace.load(PENDING)
        if pending:
            result["pending"] = {key: pending[key] for key in ("id", "deadline")}
        result["notice"] = workspace.load(NOTICE)
        outputs = {}
        try:
            outputs = connected()
            result["outputs"] = show_outputs(outputs)
            result["active"] = active_profile()
        except (Problem, ValueError) as error:
            result["runtime_error"] = str(error)
        try:
            _, _, current, repo = paired(workspace, DISPLAY)
            config = KanshiConfig(current)
            result["profiles"] = [
                {"name": name, "outputs": [
                    config.effective(name, connector) | {
                        "rates": config.rates(name, connector, outputs), "connected": connector in outputs,
                    }
                    for connector in members
                ]}
                for name, members in config.profiles.items()
            ]
            result["revision"] = revision(current)
            result["synced"] = current == repo
            previous = workspace.load(PREVIOUS)
            result["can_restore"] = result["synced"] and restorable(
                previous, workspace, result["revision"], config, outputs, result.get("active")
            )
            if "runtime_error" not in result:
                try:
                    matching_profile(config, outputs)
                    result["usable"] = True
                except Problem as error:
                    result["runtime_error"] = str(error)
        except (OSError, ValueError, Problem) as error:
            result["config_error"] = str(error)
    return result


def arm_timer(workspace, token, seconds):
    keys = ("HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "NIRI_SOCKET",
            "DBUS_SESSION_BUS_ADDRESS")
    env = [f"--setenv={key}={os.environ[key]}" for key in keys if key in os.environ]
    run("systemd-run", "--user", "--quiet", "--collect", "--expand-environment=no",
        f"--unit=mycfg-display-{token}",
        f"--on-active={seconds}s", "--timer-property=AccuracySec=100ms",
        "--timer-property=RemainAfterElapse=no",
        f"--setenv=MYCONFIG_REPO={workspace.repo}", *env,
        "--", sys.executable, str(workspace.entry), "_display-expire", token)


def start_preview(workspace, live, before, wanted, seconds, current_profile, target=None):
    after = "".join(wanted.lines)
    token = uuid4().hex
    record = dict(id=token, repo=str(workspace.repo), deadline=time.time() + seconds,
                  before=before, after=after, before_profile=current_profile)
    if target is not None:
        record["after_profile"] = target
    workspace.save(PENDING, record)
    try:
        arm_timer(workspace, token, seconds)
    except (OSError, ValueError, Problem):
        (workspace.state / PENDING).unlink(missing_ok=True)
        raise
    try:
        write_if(live, before, after)
        if target is None:
            profile = reload_display(wanted, current_profile)
        else:
            profile = switch_display(wanted, target)
        if time.time() >= record["deadline"]:
            raise Problem("显示验证完成时确认时间已到")
    except (OSError, ValueError, Problem) as error:
        result = recover(workspace, record, f"应用显示设置失败：{error}")
        raise Problem(result["message"]) from error
    return record, profile


def preview(workspace, args, restore=False):
    with workspace.locked():
        if workspace.load(PENDING):
            raise Problem("已有待确认的显示修改，请先保留或回退")
        live, _, before, _ = paired(workspace, DISPLAY, args.revision)
        config = KanshiConfig(before)
        outputs = connected()
        active = active_profile()
        profile = matching_profile(config, outputs, active)
        if not any(item.get("current_mode") is not None for item in outputs.values()):
            raise Problem("当前没有已启用的输出")
        try:
            check_modes(config, profile, outputs)
        except Problem as error:
            raise Problem(f"当前配置无法用作回退：{error}") from error
        target = None
        if restore:
            previous = workspace.load(PREVIOUS)
            if not restorable(previous, workspace, args.revision, config, outputs, active):
                raise Problem("当前版本没有可安全恢复的上一份")
            after = previous["before"]
            if "before_profile" in previous:
                target = previous["before_profile"]
                verify(config, active)
        else:
            after = config.edited(args.profile, args.output, args.enabled == "on", args.refresh, args.scale,
                                  args.position, outputs)
        wanted = KanshiConfig(after)
        if after == before and target is None:
            raise Problem("档位参数没有变化")
        check_modes(wanted, target or matching_profile(wanted, outputs, profile), outputs)
        record, profile = start_preview(workspace, live, before, wanted, args.seconds, profile, target)
        message = "请确认当前屏幕可用"
        if not restore and args.profile != profile:
            if wanted.profiles[args.profile].keys() == wanted.profiles[profile].keys():
                message = f"{args.profile} 的改动将在切换到该档位时生效。当前 {profile} 可用，请确认保留"
            else:
                message = f"{args.profile} 等待对应外屏连接。当前 {profile} 可用，请确认保留"
        workspace.save(NOTICE, {"message": message, "error": False})
        return {"id": record["id"], "deadline": record["deadline"], "message": message}


def cycle(workspace):
    with workspace.locked():
        if workspace.load(PENDING):
            raise Problem("已有待确认的显示修改，请先保留或回退")
        live, _, before, source = paired(workspace, DISPLAY)
        if before != source:
            raise Problem(f"{DISPLAY} 与 My_config 有差异，请先在维护页核对两份改动")
        config = KanshiConfig(before)
        outputs = connected()
        matches = config.matching(outputs)
        usable = [name for name in matches if not any(unavailable_modes(config, name, outputs))]
        if not usable:
            raise Problem(f"当前没有可用的显示档位（已连接：{', '.join(outputs) or '无输出'}）")
        current = active_profile()
        if current not in usable:
            raise Problem(f"当前档位 {current} 无法用作回退，请先检查显示设置")
        verify(config, current)
        if len(usable) == 1:
            return {"active": current, "changed": False, "message": f"当前连接只有 {current} 可用"}
        target = usable[(usable.index(current) + 1) % len(usable)]
        record, profile = start_preview(workspace, live, before, config, PREVIEW_SECONDS, current, target)
        return {"active": profile, "previous": current, "changed": True, **confirm(workspace, record)}


def confirm(workspace, record):
    live, source = workspace.paths(DISPLAY)
    before, after = record["before"], record["after"]
    try:
        if read(live) != after or read(source) != before:
            raise Problem("实机或 My_config 在确认期间有新的修改")
        verify(KanshiConfig(after), record.get("after_profile"))
        if time.time() >= record["deadline"]:
            raise Problem("确认时间已到")
        if read(live) != after or read(source) != before:
            raise Problem("实机或 My_config 在确认期间有新的修改")
        record["confirming"] = True
        workspace.save(PENDING, record)
        if before != after:
            write_if(source, before, after)
            if read(live) != after:
                write_if(source, after, before)
                raise Problem("实机在同步期间有新的修改")
    except (OSError, ValueError, Problem) as error:
        result = recover(workspace, record, f"无法确认：{error}")
        raise Problem(result["message"]) from error
    backup(workspace, record)
    return finish(workspace, kept_message(record))


def resolve(workspace, token, action):
    with workspace.locked():
        record = workspace.load(PENDING)
        if not record or token != record["id"]:
            if action == "expire":
                return {}
            raise Problem("这次显示预览已结束，请刷新")
        if str(workspace.repo) != record["repo"]:
            raise Problem(f"这次预览来自另一 My_config 工作区（{record['repo']}）；"
                          "请用该检出或设置 MYCONFIG_REPO 后处理，未改动当前工作区")
        if action != "confirm":
            return recover(workspace, record, "已取消" if action == "cancel" else "确认超时")
        if time.time() >= record["deadline"]:
            result = recover(workspace, record, "确认超时")
            raise Problem(result["message"])
        return confirm(workspace, record)
