from ctypes import c_float
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from itertools import combinations
from math import floor
import re
import shlex

from storage import Problem


REQUIRED_PROFILES = {
    "mobile": {"eDP-1"},
    "docked-dp1": {"eDP-1", "DP-1"},
    "docked-dp2": {"eDP-1", "DP-2"},
}
CONNECTORS = set.union(*REQUIRED_PROFILES.values())
TRANSFORMS = {"normal", "90", "180", "270", "flipped", "flipped-90", "flipped-180", "flipped-270"}
MODE = re.compile(r"([1-9][0-9]*)x([1-9][0-9]*)@([0-9]+(?:\.[0-9]{1,3})?)(?:Hz)?")
POSITION = re.compile(r"(-?[0-9]+),(-?[0-9]+)")


def scale_number(raw):
    if not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", raw) or len(raw) > 24:
        raise Problem("缩放需要 0.1 至 10 之间的数值")
    try:
        value = Decimal(raw)
    except InvalidOperation as error:
        raise Problem("缩放需要 0.1 至 10 之间的数值") from error
    if not value.is_finite() or not Decimal("0.1") <= value <= 10:
        raise Problem("缩放需要 0.1 至 10 之间的数值")
    return value


def logical_scale(scale):
    # Kanshi parses a C float, then transmits Wayland 24.8. Niri rounds to 1/120.
    fixed = round(c_float(scale).value * 256) / 256
    return floor(max(0.1, min(10, fixed)) * 120 + 0.5) / 120


def position(raw):
    match = POSITION.fullmatch(raw)
    if not match:
        raise Problem("位置需要写成 X,Y 两个整数")
    x, y = map(int, match.groups())
    if not all(-(2**31) <= axis < 2**31 for axis in (x, y)):
        raise Problem("位置超出 32 位整数范围")
    return x, y


def mode(raw):
    match = MODE.fullmatch(raw)
    if not match:
        raise Problem("档位需要明确的尺寸和刷新率，例如 2240x1400@60.002")
    width, height, hz = match.groups()
    mhz = int(Decimal(hz) * 1000)
    values = (int(width), int(height), mhz)
    if not all(0 < value < 2**31 for value in values):
        raise Problem("分辨率或刷新率超出支持范围")
    return values


def fields(tokens):
    result = {}
    remaining = iter(tokens)
    for key in remaining:
        if key in ("enable", "disable"):
            key, value = "enabled", key
        else:
            value = next(remaining, "")
            if key == "mode":
                mode(value)
            elif key == "scale":
                scale_number(value)
            elif key == "position":
                position(value)
            elif key == "transform" and value in TRANSFORMS:
                pass
            elif key == "adaptive_sync" and value in ("on", "off"):
                pass
            else:
                raise Problem(f"未知或不完整的输出参数 {key}")
        if key in result:
            raise Problem(f"重复的输出参数 {key}")
        result[key] = value
    return result


def directive(key, value):
    return value if key == "enabled" else f"{key} {value}"


@dataclass
class Output:
    name: str
    start: int
    end: int | None = None
    values: dict = field(default_factory=dict)
    properties: dict = field(default_factory=dict)


def line_with(old, body):
    left, marker, comment = old.rstrip("\r\n").partition("#")
    indent = re.match(r"\s*", left)[0]
    if not body and not marker:
        return ""
    trailing = left[len(left.rstrip()):] if marker and body else ""
    ending = old[len(old.rstrip("\r\n")):]
    return f"{indent}{body}{trailing}{marker}{comment}{ending}"


class KanshiConfig:
    def __init__(self, text):
        self.lines = text.splitlines(keepends=True)
        self.defaults, self.profiles = {}, {}
        profile = block = None
        for index, line in enumerate(self.lines):
            try:
                code = line.partition("#")[0]
                if "\0" in line or not code.isascii() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f'\\]", code):
                    raise Problem("输出指令含不支持的字符")
                tokens = shlex.split(line, comments=True)
                if not tokens:
                    continue
                if block is not None:
                    if tokens == ["}"]:
                        block.end = index
                        block = None
                        continue
                    value = fields(tokens)
                    if len(value) != 1 or block.values.keys() & value.keys():
                        raise Problem("输出块每行应有一个唯一参数")
                    block.values.update(value)
                    block.properties[next(iter(value))] = index
                elif tokens == ["}"] and profile is not None:
                    profile = None
                elif tokens[0] == "profile" and profile is None and len(tokens) == 3 and tokens[2] == "{":
                    profile = tokens[1]
                    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", profile) or profile in self.profiles:
                        raise Problem(f"无效或重复档位 {profile}")
                    self.profiles[profile] = {}
                elif tokens[0] == "output" and len(tokens) >= 2:
                    name, params = tokens[1], tokens[2:]
                    outputs = self.defaults if profile is None else self.profiles[profile]
                    if name not in CONNECTORS or name in outputs:
                        raise Problem(f"未知或重复输出 {name}")
                    output = outputs[name] = Output(name, index)
                    if params == ["{"]:
                        block = output
                    else:
                        output.values = fields(params)
                else:
                    raise Problem("无法编辑此指令，请保留原文件并从终端检查")
            except (Problem, ValueError) as error:
                raise Problem(f"kanshi/config 第 {index + 1} 行：{error}") from error
        if block is not None or profile is not None:
            raise Problem("kanshi/config 有未关闭的块")
        if not REQUIRED_PROFILES.keys() <= self.profiles.keys():
            raise Problem("kanshi/config 需要保留三个现有档位")
        for name, outputs in self.profiles.items():
            if name in REQUIRED_PROFILES and outputs.keys() != REQUIRED_PROFILES[name]:
                raise Problem(f"{name} 的连接器集合已改变")
            values = [self.effective(name, connector) for connector in outputs]
            areas = [self.area(value) for value in values if value["enabled"]]
            if not areas:
                raise Problem(f"{name} 至少需要启用一块屏幕")
            for (left, top, right, bottom), (left2, top2, right2, bottom2) in combinations(areas, 2):
                if max(left, left2) < min(right, right2) and max(top, top2) < min(bottom, bottom2):
                    raise Problem(f"{name} 中的屏幕位置重叠")

    def matching(self, outputs):
        # kanshi switch requires every connected head to have a matching output,
        # including connected heads disabled by the profile.
        return [name for name, members in self.profiles.items() if members.keys() == outputs.keys()]

    @staticmethod
    def area(value):
        x, y = value["x"], value["y"]
        w, h = value["width"], value["height"]
        if value["transform"].endswith(("90", "270")):
            w, h = h, w
        scale = logical_scale(value["scale"])
        right, bottom = x + floor(w / scale + 0.5), y + floor(h / scale + 0.5)
        if right >= 2**31 or bottom >= 2**31:
            raise Problem(f'{value["name"]} 的逻辑屏幕超出坐标范围')
        return x, y, right, bottom

    def effective(self, profile, name):
        default = self.defaults[name].values if name in self.defaults else {}
        values = default | self.profiles[profile][name].values
        if not {"mode", "enabled", "scale", "position"} <= values.keys():
            raise Problem(f"{profile} 的 {name} 缺少模式、开关、缩放或位置")
        width, height, refresh = mode(values["mode"])
        x, y = position(values["position"])
        vrr = values.get("adaptive_sync")
        return dict(name=name, enabled=values["enabled"] == "enable", width=width, height=height,
                    refresh=refresh, scale=float(values["scale"]), x=x, y=y,
                    transform=values.get("transform", "normal"), vrr=None if vrr is None else vrr == "on")

    def rates(self, profile, name, connected):
        value = self.effective(profile, name)
        if name in connected:
            return sorted({entry["refresh_rate"] for entry in connected[name]["modes"]
                           if (entry["width"], entry["height"]) == (value["width"], value["height"])})
        known = {value["refresh"]}
        if name in self.defaults and "mode" in self.defaults[name].values:
            width, height, refresh = mode(self.defaults[name].values["mode"])
            if (width, height) == (value["width"], value["height"]):
                known.add(refresh)
        for other, outputs in self.profiles.items():
            if name in outputs:
                preset = self.effective(other, name)
                if (preset["width"], preset["height"]) == (value["width"], value["height"]):
                    known.add(preset["refresh"])
        return sorted(known)

    def edited(self, profile, name, enabled, refresh, scale, coords, connected):
        if name not in self.profiles.get(profile, {}):
            raise Problem("所选档位中没有此输出")
        current = self.effective(profile, name)
        scale = scale_number(scale)
        x, y = position(coords)
        rates = self.rates(profile, name, connected)
        if refresh != current["refresh"] and refresh not in rates:
            raise Problem("刷新率不在当前尺寸的已知模式中")
        changes = {}
        if enabled != current["enabled"]:
            changes["enabled"] = "enable" if enabled else "disable"
        if refresh != current["refresh"]:
            hz = f"{refresh // 1000}.{refresh % 1000:03d}"
            changes["mode"] = f'{current["width"]}x{current["height"]}@{hz}'
        if float(scale) != current["scale"]:
            changes["scale"] = format(scale.quantize(Decimal("0.000001")), "f").rstrip("0").rstrip(".")
        if (x, y) != (current["x"], current["y"]):
            changes["position"] = f"{x},{y}"
        if not changes:
            raise Problem("档位参数没有变化")
        output = self.profiles[profile][name]
        defaults = self.defaults[name].values if name in self.defaults else {}
        for key, value in changes.items():
            if key != "enabled" and defaults.get(key) == value:
                changes[key] = None
        lines = self.lines.copy()
        if output.end is None:
            values = output.values | changes
            body = " ".join(directive(key, value) for key, value in values.items() if value is not None)
            lines[output.start] = line_with(lines[output.start], f"output {name} {body}".rstrip())
        else:
            added = []
            for key, value in changes.items():
                if key in output.properties:
                    index = output.properties[key]
                    lines[index] = line_with(lines[index], directive(key, value) if value is not None else "")
                elif value is not None:
                    indent = re.match(r"\s*", lines[output.start])[0] + "    "
                    added.append(f"{indent}{directive(key, value)}\n")
            lines[output.end:output.end] = added
        return "".join(lines)
