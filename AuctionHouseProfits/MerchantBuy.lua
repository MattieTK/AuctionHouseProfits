-- Buy any amount from a merchant. Shift-clicking an item at a merchant opens
-- this box instead of Blizzard's, which stops at one stack: type 200 and it
-- buys 200, a stack at a time (see Merchant.lua).
local ADDON, ns = ...
local M, R, U = ns.Model, ns.Merchant, ns.UI
local V = { attached = false, amounts = {} }
ns.MerchantBuy = V

local BAD, MUTED = "ffee7a7a", "ff9d9a8f"
local function color(hex, s) return "|c" .. hex .. s .. "|r" end
local function count(n) return BreakUpLargeNumbers and BreakUpLargeNumbers(n) or tostring(n) end
local function say(message)
    if DEFAULT_CHAT_FRAME then DEFAULT_CHAT_FRAME:AddMessage("|cffe8bd55Auction House Profits:|r " .. message) end
end

local SHORT = { gold = "all you can afford", bags = "all your bags take", stock = "all in stock" }

local function label(parent, template)
    local fs = parent:CreateFontString(nil, "OVERLAY", template or "GameFontHighlightSmall")
    fs:SetJustifyH("LEFT")
    return fs
end

local function button(parent, text, w)
    local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
    b:SetSize(w, 22)
    b:SetText(text)
    return b
end

function V:Build()
    if self.frame then return self.frame end
    local app = self.app
    local f = CreateFrame("Frame", "AuctionHouseProfitsBuyMany", MerchantFrame or UIParent, "BackdropTemplate")
    f:SetSize(270, 140)
    f:SetFrameStrata("DIALOG")
    f:SetClampedToScreen(true)
    f:EnableMouse(true)
    f:Hide()
    local ok, err = app.ui:Style(f, "dialog")
    if not ok and err then app.log:Warn(err.message) end
    self.frame = f

    local icon = f:CreateTexture(nil, "ARTWORK")
    icon:SetSize(20, 20)
    icon:SetPoint("TOPLEFT", 12, -10)
    self.icon = icon
    local name = label(f, "GameFontNormal")
    name:SetPoint("LEFT", icon, "RIGHT", 6, 0)
    name:SetPoint("RIGHT", f, "RIGHT", -30, 0)
    name:SetWordWrap(false)
    self.name = name
    local close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
    close:SetPoint("TOPRIGHT", -2, -2)
    close:SetScript("OnClick", function() V:Close() end)

    local amountLabel = label(f, "GameFontNormalSmall")
    amountLabel:SetPoint("TOPLEFT", 12, -42)
    amountLabel:SetText("Buy")
    local box = CreateFrame("EditBox", nil, f, "InputBoxTemplate")
    box:SetSize(56, 20)
    box:SetPoint("LEFT", amountLabel, "RIGHT", 10, 0)
    box:SetAutoFocus(false)
    box:SetNumeric(true)
    box:SetMaxLetters(5)
    box:SetScript("OnTextChanged", function() V:Refresh() end)
    box:SetScript("OnEnterPressed", function() V:Buy() end)
    box:SetScript("OnEscapePressed", function() V:Close() end)
    self.box = box
    local plus = button(f, "+ stack", 64)
    plus:SetPoint("LEFT", box, "RIGHT", 6, 0)
    plus:SetScript("OnClick", function() V:AddStack() end)
    self.plus = plus
    local most = button(f, "Max", 50)
    most:SetPoint("LEFT", plus, "RIGHT", 2, 0)
    most:SetScript("OnClick", function() V:Max() end)
    self.most = most

    local summary = label(f)
    summary:SetPoint("TOPLEFT", 12, -68)
    summary:SetPoint("RIGHT", f, "RIGHT", -12, 0)
    summary:SetWordWrap(true)
    self.summary = summary

    local buy = button(f, "Buy", 120)
    buy:SetPoint("BOTTOMLEFT", 12, 10)
    buy:SetScript("OnClick", function() if R:IsBuying() then R:StopBuying() else V:Buy() end end)
    self.buyButton = buy
    local cancel = button(f, "Close", 80)
    cancel:SetPoint("BOTTOMRIGHT", -12, 10)
    cancel:SetScript("OnClick", function() V:Close() end)
    return f
end

function V:Amount() return tonumber(self.box and self.box:GetText() or "") or 0 end

function V:SetAmount(n)
    self.box:SetText(tostring(math.max(0, math.floor(n))))
    self:Refresh()
end

-- One more of the item's stacks (20 thread), on top of what's typed.
function V:AddStack()
    local o = self.index and R:Offer(self.index)
    if not o then return end
    self:SetAmount(self:Amount() + math.max(o.per, o.stack or o.most))
end

-- As many as you can afford, your bags take, and the merchant has.
function V:Max()
    if not self.index then return end
    local plan = R:Plan(self.index, 99999)
    self:SetAmount(plan and plan.units or 0)
end

-- index: the merchant item; anchor: its button.
function V:Open(index, anchor)
    local o = R:Offer(index)
    if not o then return false end
    local f = self:Build()
    self.index, self.id = index, o.id
    f:ClearAllPoints()
    if anchor then f:SetPoint("BOTTOMLEFT", anchor, "TOPLEFT", 0, 2) else f:SetPoint("CENTER") end
    self.icon:SetTexture(o.icon)
    self.name:SetText(o.name or ("item:" .. o.id))
    f:Show()
    self:SetAmount(self.amounts[o.id] or math.max(o.per, o.stack or o.most))
    self.box:SetFocus()
    if self.box.HighlightText then self.box:HighlightText() end
    return true
end

function V:Close()
    if R:IsBuying() then R:StopBuying() end
    if self.frame then self.frame:Hide() end
end

function V:Buy()
    if not self.index or R:IsBuying() then return end
    local want = self:Amount()
    local ok, why = R:BuyMany(self.index, want)
    if ok then
        self.amounts[self.id] = want
        if self.box.ClearFocus then self.box:ClearFocus() end
    elseif UIErrorsFrame and why then
        UIErrorsFrame:AddMessage(why, 1, .3, .3)
    end
    self:Refresh()
end

-- A purchase run ended: say what it came to.
function V:Finished(b)
    if b.bought <= 0 then
        say("Bought nothing" .. (b.why and (": " .. b.why) or "."))
        return
    end
    local what = count(b.bought) .. " " .. (b.name or "items") .. " for " .. U.Money(b.spent)
    if b.bought < b.units then
        say("Bought " .. what .. " of " .. count(b.units) .. (b.why and (": " .. b.why) or "."))
    else
        say("Bought " .. what .. ".")
        if self.frame and self.frame:IsShown() and self.id == b.id then self.frame:Hide() end
    end
end

function V:Refresh()
    local f = self.frame
    if not f or not f:IsShown() or not self.index then return end
    local b = R.buying
    if b and b.index == self.index then
        self.summary:SetText(string.format("Buying %s of %s...%s", count(b.bought), count(b.units),
            b.stop and " stopping" or ""))
        self.buyButton:SetText("Stop")
        self.buyButton:SetEnabled(not b.stop)
        self.plus:SetEnabled(false)
        self.most:SetEnabled(false)
        return
    end
    self.buyButton:SetText("Buy")
    self.plus:SetEnabled(true)
    self.most:SetEnabled(true)
    local want = self:Amount()
    local plan, why, o = R:Plan(self.index, want)
    local last = R.last and R.last.index == self.index and R.last.bought < R.last.units and R.last or nil
    local lines = {}
    if last then
        lines[1] = color(BAD, string.format("Bought %s of %s%s", count(last.bought), count(last.units),
            last.why and (": " .. last.why) or "."))
    end
    if plan then
        local text = string.format("%s for %s", count(plan.units), U.Money(plan.cost))
        if #plan.calls > 1 then text = text .. color(MUTED, string.format(" (%d purchases)", #plan.calls)) end
        lines[#lines + 1] = text
        if plan.short then
            lines[#lines + 1] = color(BAD, string.format("Only %s: %s.", count(plan.units), SHORT[plan.short]))
        elseif plan.units > want then
            lines[#lines + 1] = color(MUTED, string.format("Sold %s at a time.", count(o.per)))
        end
        self.buyButton:SetText("Buy " .. count(plan.units))
    else
        lines[#lines + 1] = color(BAD, why or "Can't buy that here.")
    end
    self.summary:SetText(table.concat(lines, "\n"))
    self.buyButton:SetEnabled(plan ~= nil)
end

-- The merchant's own item buttons are MerchantItem1ItemButton and so on.
local function merchantButton(owner)
    if type(owner) ~= "table" or type(owner.GetName) ~= "function" or type(owner.GetID) ~= "function" then return nil end
    local name = owner:GetName()
    if type(name) ~= "string" or not name:match("^MerchantItem%d+ItemButton$") then return nil end
    if type(MerchantFrame) == "table" and MerchantFrame.selectedTab and MerchantFrame.selectedTab ~= 1 then return nil end
    return owner:GetID()
end

-- Blizzard opened its one-stack box for a merchant item: swap in ours.
function V:OnSplitOpened(owner)
    if not self.app:Get("merchantBuyMany") then return end
    local index = merchantButton(owner)
    if not index or not R:Offer(index) then return end
    if type(StackSplitFrame) == "table" and StackSplitFrame.Hide then StackSplitFrame:Hide() end
    self:Open(index, owner)
end

function V:Attach(app, core)
    if self.attached then return true end
    self.app, self.core = app, core
    local ok
    if type(StackSplitFrame) == "table" and type(StackSplitFrame.OpenStackSplitFrame) == "function" then
        ok = core:PostHook(StackSplitFrame, "OpenStackSplitFrame", function(_, _, owner) V:OnSplitOpened(owner) end)
    elseif type(OpenStackSplitFrame) == "function" then
        ok = core:PostHook("OpenStackSplitFrame", function(_, owner) V:OnSplitOpened(owner) end)
    end
    if not ok then app.log:Info("Buying more than a stack from merchants is unavailable") end
    self.attached = true
    return ok == true
end
