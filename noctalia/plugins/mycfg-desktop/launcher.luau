barWidget.setGlyph("adjustments-horizontal")
barWidget.setText("桌面管理")
barWidget.setTooltip("打开桌面管理")

function onClick()
    noctalia.togglePanel("mycfg/desktop:panel")
end
