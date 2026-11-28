shortcut.setLabel("防休眠 · 管理")
shortcut.setIcon("caffeine-off")

function onClick()
    noctalia.runAsync({ "noctalia", "msg", "caffeine-toggle" }, function(result)
        if result.exitCode ~= 0 then
            noctalia.notifyError("无法切换防休眠", result.stderr ~= "" and result.stderr or result.stdout)
        end
    end)
end

function onRightClick()
    noctalia.togglePanel("mycfg/desktop:panel")
end
