local defaultGlyph = "device-desktop-question"
local tooltip = "桌面管理 · 显示档位："
barWidget.setGlyph(defaultGlyph)
barWidget.setText("")
barWidget.setTooltip(tooltip .. "未知")
noctalia.setUpdateInterval(2000)

local profiles = {
    mobile = { label = "内屏 eDP-1", glyph = "device-laptop" },
    ["docked-dp1"] = { label = "外接 DP-1", glyph = "device-desktop" },
    ["docked-dp2"] = { label = "双屏 DP-2", glyph = "devices" },
    ["docked-dp1-dual"] = { label = "双屏 DP-1", glyph = "devices" },
    ["docked-dp2-external"] = { label = "外接 DP-2", glyph = "device-desktop" },
}
local currentProfile = nil
local running = false

function update()
    if running then return end
    running = noctalia.runAsync({ "env", "LC_ALL=C", "kanshictl", "status" }, function(result)
        running = false
        local profile = result.exitCode == 0 and not result.timedOut
            and result.stdout:match("^Current profile: ([%w_-]+)%s*$")
            or nil
        if profile == currentProfile then return end
        currentProfile = profile
        local presentation = profiles[profile]
        barWidget.setGlyph(presentation and presentation.glyph or defaultGlyph)
        barWidget.setTooltip(tooltip .. (presentation and presentation.label or profile or "未知"))
    end, 1500)
end

function onClick()
    noctalia.togglePanel("mycfg/desktop:panel")
end
