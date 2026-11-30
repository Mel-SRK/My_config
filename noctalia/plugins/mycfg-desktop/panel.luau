local helper = noctalia.expandPath("~/.local/bin/mycfg-desktop")
local pages = {
    display = { label = "显示", glyph = "device-desktop", commands = { "display-status" } },
    integration = { label = "桌面集成", glyph = "adjustments-horizontal", commands = { "portal-status", "mime-status" } },
    maintenance = { label = "维护", glyph = "tool", commands = { "maintenance" } },
}
local page = "display"
local data, errors, choices = {}, {}, {}
local pending, message, messageError
local sequence, busy = 0, 0
local profileIndex, outputIndex, draft = 1, 1, nil
local selectActive = true
local fieldsVersion = 0
local render, refresh

local function text(value, props)
    props = props or {}
    props.text = value
    return ui.label(props)
end

local function heading(value)
    return text(value, { fontSize = 15, fontWeight = "semibold" })
end

local function detail(value, color)
    return text(value, { color = color or "on_surface_variant", maxWidth = 580, maxLines = 5 })
end

local function card(children)
    return ui.column({ padding = 12, radius = 12, gap = 8, fill = "surface_container" }, children)
end

local function button(label, action, enabled, variant, glyph)
    return ui.button({
        text = label, onClick = action, enabled = enabled ~= false,
        variant = variant or "default", glyph = glyph, controlSize = "sm",
    })
end

local function select(values, selected, change, enabled, width)
    return ui.select({
        options = values, selectedIndex = selected - 1, width = width,
        controlSize = "sm", enabled = enabled,
        onChange = function(index)
            local choice = tonumber(index)
            if choice and values[choice + 1] then change(choice + 1) end
        end,
    })
end

local function decimal(value, precision)
    return (string.format("%." .. precision .. "f", value):gsub("0+$", ""):gsub("%.$", ""))
end

local function hz(millihertz)
    return decimal(millihertz / 1000, 3) .. " Hz"
end

local function query(args, callback)
    local argv = { helper }
    for _, arg in ipairs(args) do table.insert(argv, tostring(arg)) end
    local started = noctalia.runAsync(argv, function(result)
        if result.timedOut then
            callback(nil, "桌面管理命令超时")
            return
        end
        if result.stdoutTruncated then
            callback(nil, "命令输出过长，请从终端运行 " .. args[1])
            return
        end
        local parsed = noctalia.json.decode(result.stdout)
        if type(parsed) == "table" and parsed.ok == true then
            callback(parsed, nil)
        else
            local errorText = type(parsed) == "table" and parsed.error or result.stderr
            callback(nil, type(errorText) == "string" and errorText ~= "" and errorText
                or "桌面管理命令没有返回结果")
        end
    end, 15000)
    if not started then callback(nil, "暂时无法启动桌面管理命令") end
end

local function loadDraft()
    local display = data["display-status"]
    if display and selectActive then
        for index, member in ipairs(display.profiles) do
            if member.name == display.active then profileIndex = index end
        end
        selectActive = false
    end
    if display and #display.profiles > 0 then profileIndex = math.clamp(profileIndex, 1, #display.profiles) end
    local profile = display and display.profiles[profileIndex]
    if profile then outputIndex = math.clamp(outputIndex, 1, #profile.outputs) end
    local output = profile and profile.outputs[outputIndex]
    draft = output and {
        enabled = output.enabled, refresh = output.refresh,
        scale = tostring(output.scale), position = output.x .. "," .. output.y,
    }
    fieldsVersion += 1
end

refresh = function()
    sequence += 1
    local request = sequence
    local commands = table.clone(pages[page].commands)
    if page ~= "display" then table.insert(commands, "display-status") end
    busy = #commands
    choices = {}
    for _, command in ipairs(commands) do
        errors[command] = nil
        query({ command }, function(result, err)
            if request ~= sequence then return end
            busy -= 1
            data[command], errors[command] = result, err
            if command == "display-status" then
                pending = result and result.pending
                loadDraft()
            end
            render()
        end)
    end
    render()
end

local function perform(args)
    if busy ~= 0 then return end
    local request = sequence
    busy = 1
    message = nil
    render()
    query(args, function(result, err)
        if request ~= sequence then return end
        message, messageError = err or result.message, err ~= nil
        refresh()
    end)
end

local function navigate(target)
    if busy ~= 0 then return end
    page = target
    message, messageError = nil, false
    refresh()
end

local function displayPage()
    local result = data["display-status"]
    local rows = { heading("当前输出") }
    if not result then return rows end
    local outputs = {}
    table.insert(outputs, detail("kanshi 档位  " .. (result.active or "未知")))
    for _, item in ipairs(result.outputs) do
        local value = item.name .. "  已关闭"
        if item.current then
            local mode, logical = item.current, item.logical
            value = string.format("%s  %d×%d · %s · %s× · %d,%d · %s · VRR %s",
                item.name, mode.width, mode.height, hz(mode.refresh_rate), decimal(logical.scale, 6),
                logical.x or 0, logical.y or 0, logical.transform or "", item.vrr and "开" or "关")
        end
        table.insert(outputs, detail(value, "on_surface"))
    end
    table.insert(rows, card(outputs))
    if result.runtime_error then table.insert(rows, detail(result.runtime_error, "error")) end
    if result.config_error then table.insert(rows, detail(result.config_error, "error")) end
    if result.notice and not message then
        table.insert(rows, detail(result.notice.message, result.notice.error and "error" or nil))
    end
    if #result.profiles == 0 then return rows end
    if not result.synced and not pending then
        table.insert(rows, detail("实机与 My_config 有差异。请先到维护页检查。", "error"))
    end

    local profileNames = {}
    for _, profile in ipairs(result.profiles) do table.insert(profileNames, profile.name) end
    local profile = result.profiles[profileIndex]
    local output = profile.outputs[outputIndex]
    local outputNames = {}
    for _, member in ipairs(profile.outputs) do table.insert(outputNames, member.name) end
    local ready = busy == 0 and result.usable and result.synced and pending == nil
    local editable = ready and draft ~= nil
    local fields = {
        ui.row({ gap = 8 }, {
            select(profileNames, profileIndex, function(index)
                profileIndex, outputIndex = index, 1
                loadDraft()
                render()
            end, busy == 0, 174),
            select(outputNames, outputIndex, function(index)
                outputIndex = index
                loadDraft()
                render()
            end, busy == 0, 122),
            ui.spacer({ flexGrow = 1 }),
            detail(output.connected and "已连接" or "未连接 · 仅列已知模式"),
        }),
    }
    if draft then
        local rates, rateNames, rateIndex = {}, {}, 1
        for _, rate in ipairs(output.rates) do table.insert(rates, rate) end
        if not table.find(rates, output.refresh) then table.insert(rates, output.refresh) end
        for index, rate in ipairs(rates) do
            if rate == draft.refresh then rateIndex = index end
            table.insert(rateNames, hz(rate))
        end
        table.insert(fields, ui.row({ gap = 8, align = "center" }, {
            detail(string.format("%d×%d", output.width, output.height), "on_surface"),
            select(rateNames, rateIndex, function(index) draft.refresh = rates[index]; render() end,
                editable, 142),
            ui.spacer({ flexGrow = 1 }),
            detail("启用"),
            ui.toggle({ checked = draft.enabled, enabled = editable,
                onChange = function(value) draft.enabled = value == "true"; render() end }),
        }))
        table.insert(fields, ui.row({ gap = 12 }, {
            ui.column({ gap = 5 }, {
                detail("缩放"),
                ui.input({ key = "scale-" .. fieldsVersion, value = draft.scale, width = 130,
                    enabled = editable, controlSize = "sm",
                    onChange = function(value) draft.scale = value; render() end }),
            }),
            ui.column({ gap = 5 }, {
                detail("位置 X,Y"),
                ui.input({ key = "position-" .. fieldsVersion, value = draft.position, width = 170,
                    enabled = editable, controlSize = "sm",
                    onChange = function(value) draft.position = value; render() end }),
            }),
        }))
        local changed = draft.enabled ~= output.enabled or draft.refresh ~= output.refresh
            or draft.scale ~= tostring(output.scale) or draft.position ~= output.x .. "," .. output.y
        table.insert(fields, ui.row({ gap = 8 }, {
            button("预览改动", function()
                perform({ "display-apply", result.revision, profile.name, output.name,
                    draft.enabled and "on" or "off", draft.refresh, draft.scale, "--position=" .. draft.position })
            end, editable and changed, "primary"),
            button("恢复上一份", function() perform({ "display-restore", result.revision }) end,
                ready and result.can_restore == true, "outline"),
        }))
    end
    table.insert(rows, heading("编辑档位"))
    table.insert(rows, card(fields))
    return rows
end

local function choiceRow(key, options, configured, save, enabled, preferred, matches)
    if #options == 0 then return detail("没有可选择的已安装项目") end
    local index = choices[key] or 1
    local selected = preferred or configured
    local labels = {}
    for i, item in ipairs(options) do
        table.insert(labels, item.label)
        if not choices[key] and selected == item.id then index = i end
    end
    local unchanged
    if matches then
        unchanged = matches(options[index].id)
    end
    if unchanged == nil then
        unchanged = options[index].id == configured
    end
    return ui.row({ gap = 8, align = "center" }, {
        select(labels, index, function(value) choices[key] = value; render() end, enabled, 270),
        button("保存", function() save(options[index].id) end, enabled and not unchanged,
            "primary"),
    })
end

local function integrationPage()
    local rows = {
        ui.row({ gap = 8, align = "center" }, {
            heading("应用门户"),
            ui.spacer({ flexGrow = 1 }),
            button("主题设置", function()
                noctalia.runAsync({ "noctalia", "msg", "settings-open", "appearance" }, function(result)
                    if result.exitCode ~= 0 then noctalia.notifyError("无法打开主题设置", result.stderr) end
                end)
            end, true, "outline", "palette"),
        }),
    }
    local portal = data["portal-status"]
    if portal then
        local state = "Portal 生效状态未知，应用交互待验证"
        if portal.pending then
            state = "待生效 · Portal 下次启动时加载，应用交互待验证"
        elseif portal.restart_since_save then
            state = "Portal 的启动时间晚于配置写入，应用交互待验证"
        end
        table.insert(rows, detail(state, "on_surface"))
        if portal.notice then table.insert(rows, detail(portal.notice, "error")) end
        if portal.requests then table.insert(rows, detail("Portal 当前有正在处理的请求")) end
        if portal.sessions then table.insert(rows, detail("Portal 当前有活动会话")) end
        if portal.casts and portal.casts > 0 then
            table.insert(rows, detail("Niri 当前有 " .. portal.casts .. " 项共享"))
        end
        for _, errorText in ipairs(portal.provider_errors) do table.insert(rows, detail(errorText, "error")) end
        if not portal.synced then table.insert(rows, detail("Portal 配置有漂移，请先查看维护页。", "error")) end
        for _, item in ipairs(portal.interfaces) do
            local name = item.name
            local label = (name == "FileChooser" and "文件选择器" or "屏幕共享") .. " · " .. name
            local configured = item.configured ~= "" and item.configured or ("跟随 " .. portal.default)
            local children = {
                heading(label),
                detail("配置顺序  " .. configured),
                detail("候选  " .. (#item.available > 0 and table.concat(item.available, "、") or "无")),
            }
            if name == "ScreenCast" then
                table.insert(children, detail(
                    "niri 和 GNOME 支持单窗口。wlr 仅整屏。GNOME 是启动时后备和手动退路。"))
            end
            local presets = {}
            local configuredPreset
            for _, preset in ipairs(item.presets or {}) do
                if preset.available then
                    table.insert(presets, { id = preset.id, label = preset.label .. "  " .. preset.sequence })
                    if preset.sequence == item.configured then configuredPreset = preset.id end
                else
                    table.insert(children, detail(preset.label .. " 不可选：缺少 " ..
                        table.concat(preset.missing, "、"), "error"))
                end
            end
            if #presets > 0 then
                table.insert(children, choiceRow(name .. "-preset", presets, configuredPreset,
                    function(value)
                        perform({ "portal-set", portal.revision, name, value })
                    end, busy == 0 and portal.synced))
            else
                local opts = {}
                for _, id in ipairs(item.available) do table.insert(opts, { id = id, label = id }) end
                local preferred
                for id in item.configured:gmatch("[^;]+") do
                    if table.find(item.available, id) then
                        preferred = id
                        break
                    end
                end
                table.insert(children, choiceRow(name, opts, item.configured:match("^([^;]+)"), function(value)
                    perform({ "portal-set", portal.revision, name, value })
                end, busy == 0 and portal.synced, preferred))
            end
            table.insert(rows, card(children))
        end
        table.insert(rows, ui.row({ gap = 8 }, {
            button("恢复最近的 Portal 修改", function()
                perform({ "portal-restore", portal.revision })
            end, busy == 0 and portal.can_restore == true, "outline"),
        }))
    end
    table.insert(rows, heading("默认应用"))
    local mime = data["mime-status"]
    if mime then
        for _, item in ipairs(mime.types) do
            local name = item.name
            local children = {
                heading(item.label), detail(item.current ~= "" and item.current or "未配置"),
            }
            for _, current in ipairs(item.currents or {}) do
                if current.mime ~= name then
                    table.insert(children, detail(current.mime .. "  " ..
                        (current.current ~= "" and current.current or "未配置")))
                end
            end
            local function allCurrent(app)
                local currents = item.currents or {}
                if #currents <= 1 then return nil end
                for _, current in ipairs(currents) do
                    if current.current ~= app then return false end
                end
                return true
            end
            table.insert(children, choiceRow(name, item.available, item.current, function(value)
                perform({ "mime-set", mime.revision, name, value })
            end, busy == 0, nil, allCurrent))
            table.insert(rows, card(children))
        end
    end
    return rows
end

local function maintenancePage()
    local rows = {
        ui.row({ gap = 8 }, {
            button("显示回退", function() navigate("display") end, busy == 0, "outline"),
            button("Portal 回退", function() navigate("integration") end, busy == 0, "outline"),
        }),
    }
    local result = data.maintenance
    if result then
        for _, check in ipairs(result.checks) do
            local state = check.state == "ok" and "正常" or check.state == "attention" and "待处理" or "错误"
            local children = {
                ui.row({ gap = 10, align = "center" }, {
                    heading(check.name), ui.spacer({ flexGrow = 1 }),
                    detail(state, check.state == "error" and "error" or "primary"),
                }),
            }
            for _, line in ipairs(string.split(check.text, "\n")) do
                if line ~= "" then table.insert(children, detail(line)) end
            end
            table.insert(rows, card(children))
        end
    end
    return rows
end

local function secondsLeft()
    return math.max(0, math.ceil(pending.deadline - noctalia.nowMs() / 1000))
end

render = function()
    local tabs = {}
    for _, key in ipairs({ "display", "integration", "maintenance" }) do
        table.insert(tabs, button(pages[key].label, function() navigate(key) end, busy == 0,
            page == key and "primary" or "ghost", pages[key].glyph))
    end
    local children = {
        ui.row({ gap = 8, align = "center" }, {
            ui.glyph({ name = "adjustments-horizontal", size = 19, color = "primary" }),
            text("桌面管理", { fontSize = 19, fontWeight = "bold" }),
            ui.spacer({ flexGrow = 1 }),
            button("刷新", function() refresh() end, busy == 0, "ghost", "refresh"),
            ui.button({ glyph = "x", onClick = function() panel.close() end, variant = "ghost", controlSize = "sm",
                tooltip = "关闭" }),
        }),
        ui.row({ gap = 5 }, tabs),
    }
    if pending then
        local token, remaining = pending.id, secondsLeft()
        table.insert(children, card({
            detail(remaining > 0 and "未确认的显示改动 · " .. remaining .. " 秒后回退" or "确认时间已到，检查回退状态"),
            ui.row({ gap = 8 }, {
                button("保留", function() perform({ "display-confirm", token }) end, remaining > 0 and busy == 0,
                    "primary"),
                button("回退", function() perform({ "display-cancel", token }) end, busy == 0, "outline"),
            }),
        }))
    end
    if busy > 0 then table.insert(children, detail("正在读取或应用设置…")) end
    if message then table.insert(children, detail(message, messageError and "error" or "primary")) end
    local views = { display = displayPage, integration = integrationPage, maintenance = maintenancePage }
    local content = views[page]()
    for _, command in ipairs(pages[page].commands) do
        if errors[command] then table.insert(content, 1, detail(errors[command], "error")) end
    end
    table.insert(children, ui.scroll({ key = page, flexGrow = 1, gap = 10 }, content))
    panel.render(ui.column({ flexGrow = 1, clip = true, padding = 16, gap = 10 }, children))
    panel.setWantsSecondTicks(pending ~= nil)
end

function onOpen(context)
    page = pages[context] and context or "display"
    message, messageError = nil, false
    selectActive, profileIndex, outputIndex = true, 1, 1
    refresh()
end

function onClose()
    sequence += 1
    busy = 0
end

function update()
    if pending and secondsLeft() == 0 and busy == 0 then
        refresh()
    elseif pending then
        render()
    end
end
