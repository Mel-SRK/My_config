#!/usr/bin/env python3
"""A private fake display session and a one-shot scheduler for the CLI tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tomllib

sys.dont_write_bytecode = True
fixture = Path(os.environ["MYCFG_DESKTOP_FIXTURE"])
name = Path(sys.argv[0]).name
args = sys.argv[1:]

if name == "systemd-run" and args[:1] == ["wait"]:
    time.sleep(int(args[1]))
    sys.exit(subprocess.call(args[2:]))

with (fixture / "commands").open("a") as stream:
    print(name, *args, file=stream)

if name == "systemd-run":
    if (fixture / "timer-failure").exists():
        sys.exit("timer rejected")
    limit = next(arg.split("=", 1)[1][:-1] for arg in args if arg.startswith("--on-active="))
    options, command = args[:args.index("--")], args[args.index("--") + 1:]
    env = dict(os.environ)
    for option in options:
        if option.startswith("--setenv="):
            key, value = option.removeprefix("--setenv=").split("=", 1)
            env[key] = value
    with (fixture / "timer.log").open("a") as stream:
        subprocess.Popen([sys.executable, __file__, "wait", limit, *command], env=env,
                         stdin=subprocess.DEVNULL, stdout=stream, stderr=stream, start_new_session=True)
elif name == "niri":
    if args == ["msg", "--json", "outputs"]:
        print((fixture / "outputs.json").read_text())
    elif args == ["msg", "--json", "casts"]:
        print('[{"session_id":1}]')
    else:
        sys.exit("unexpected niri request")
elif name == "kanshictl":
    state = fixture / "outputs.json"
    outputs = json.loads(state.read_text())
    active_file = fixture / "kanshi-active"
    if args == ["status"]:
        print("Current profile:", active_file.read_text() if active_file.exists() else "mobile")
    elif args == ["reload"] or (len(args) == 2 and args[0] == "switch"):
        action = args[0]
        failure = fixture / f"{action}-failure"
        if failure.exists():
            failure.unlink()
            sys.exit(f"{action} rejected")
        ignored = fixture / f"{action}-ignored"
        if ignored.exists():
            ignored.unlink()
            sys.exit(0)
        shifted = fixture / "scale-shifted"
        shift = 1 / 120 if shifted.exists() else 0
        shifted.unlink(missing_ok=True)
        sys.path.insert(0, str(Path.home() / ".local/lib/mycfg-desktop"))
        from kanshi_config import KanshiConfig, logical_scale
        config = KanshiConfig((Path.home() / ".config/kanshi/config").read_text())
        matches = config.matching(outputs)
        active = next(iter(matches), None) if action == "reload" else args[1]
        if active not in matches:
            sys.exit("profile does not match connected outputs")
        for name, output in outputs.items():
            value = config.effective(active, name)
            output["current_mode"] = None
            if value["enabled"]:
                output["current_mode"] = next(index for index, entry in enumerate(output["modes"])
                                              if entry["refresh_rate"] == value["refresh"])
            output["logical"] = {"x": value["x"], "y": value["y"], "scale": logical_scale(value["scale"]) + shift,
                                 "transform": "Normal"} if value["enabled"] else None
            if value["vrr"] is not None:
                output["vrr_enabled"] = value["vrr"] and value["enabled"]
        staged = state.with_suffix(".next")
        staged.write_text(json.dumps(outputs))
        staged.replace(state)
        active_file.write_text(active)
    else:
        sys.exit("unexpected kanshi request")
elif name == "busctl":
    if "NameHasOwner" in args:
        print("b false" if (fixture / "portal-stopped").exists() else "b true")
    elif "GetNameOwner" in args:
        print('s ":1.4"')
    elif "GetConnectionUnixProcessID" in args:
        print("u 2010")
    elif "tree" in args:
        assert args[-1] == ":1.4" and "--auto-start=no" in args
        print("/org/freedesktop/portal/desktop/request/1_9/chooser")
        print("/org/freedesktop/portal/desktop/session/1_5/cast")
    elif "get-property" in args:
        print("u 2010")
        print("t", (fixture / "portal-start").read_text())
    else:
        sys.exit("unexpected D-Bus request")
elif name == "pacman":
    if (fixture / "pacman-failure").exists():
        sys.exit("database unavailable")
    if args in (["-Qq"], ["-Qen"]):
        print("example-installed")
    elif args != ["-Qem"]:
        sys.exit("unexpected pacman request")
elif name == "noctalia":
    if (fixture / "noctalia-offline").exists():
        sys.exit("noctalia is not running")
    state = fixture / "noctalia-runtime.json"
    values = json.loads(state.read_text())
    assert args[0] == "msg" and args[2] in values, args
    if args[1] == "config-get":
        print(values[args[2]])
    else:
        assert args[1] == "config-set", args
        blocked = fixture / "noctalia-blocked-key"
        if blocked.exists() and blocked.read_text() == args[2]:
            sys.exit("Noctalia rejected this key")
        tomllib.loads("value = " + args[3])
        values[args[2]] = args[3]
        state.write_text(json.dumps(values))
        print("ok")
else:
    sys.exit(f"unexpected service request {name}")
