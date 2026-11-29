barWidget.setGlyph("adjustments-horizontal")
barWidget.setText("显示 · 未知")
barWidget.setTooltip("打开桌面管理 · Win+P 切换显示档位")
noctalia.setUpdateInterval(2000)

local labels = {
    mobile = "内屏",
    ["docked-dp1"] = "外接 DP-1",
    ["docked-dp2"] = "双屏 DP-2",
    ["docked-dp1-dual"] = "双屏 DP-1",
    ["docked-dp2-external"] = "外接 DP-2",
}
local label = "未知"
local running = false

function update()
    if running then return end
    running = noctalia.runAsync({ "env", "LC_ALL=C", "kanshictl", "status" }, function(result)
        running = false
        local profile = result.exitCode == 0 and not result.timedOut
            and result.stdout:match("^Current profile: ([%w_-]+)%s*$")
        local nextLabel = profile and (labels[profile] or profile) or "未知"
        if nextLabel ~= label then
            label = nextLabel
            barWidget.setText("显示 · " .. label)
        end
    end, 1500)
end

function onClick()
    noctalia.togglePanel("mycfg/desktop:panel")
end
