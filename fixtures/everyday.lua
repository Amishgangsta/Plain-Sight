#!/usr/bin/lua
-- ============================================================
-- ORIGINAL SOFTWARE
--
-- Creator: Randy Vickers
-- Software Architect: Randy Vickers
-- Copyright (c) 2026 Randy Vickers
--
-- License: MIT (see the LICENSE file)
-- PlainSight is distributed under the MIT License, permitting use,
-- modification, redistribution, and commercial application, subject to
-- preservation of the original copyright and license notices.
-- ============================================================

-- A small tea shop: what is in stock, what gets sold and a daily log.
local json = require("json")
local format = string.format
local log_file <const> = "sales.log"

--- One shop with its stock.
local Shop = {}
Shop.__index = Shop

--- Open a new shop.
-- @param name the name over the door
function Shop.new(name)
  local shop = setmetatable({ name = name, stock = {}, sold = 0 }, Shop)
  return shop
end

--- Put tea on the shelf.
function Shop:add(tea, price, count)
  if not tea or tea == "" then
    error("a tea needs a name")
  end
  self.stock[tea] = { price = price, count = count or 1 }
end

function Shop:sell(tea, wanted)
  local entry = self.stock[tea]
  if entry == nil then
    return false, "not in stock"
  elseif entry.count < wanted then
    return false, "not enough left"
  end
  entry.count = entry.count - wanted
  self.sold = self.sold + wanted * entry.price
  return true
end

local function round(amount)
  return math.floor(amount * 100 + 0.5) / 100
end

function Shop:report()
  local names = {}
  for tea, entry in pairs(self.stock) do
    if entry.count > 0 then
      names[#names + 1] = tea
    end
  end
  table.sort(names, function(a, b) return a < b end)
  return table.concat(names, ", ")
end

local prices = { "green", "black", "mint" }

local function save(line)
  local file <close> = assert(io.open(log_file, "a"))
  file:write(line, "\n")
end

local function load_orders(path)
  local ok, orders = pcall(json.decode, path)
  if not ok or type(orders) ~= "table" then
    return {}
  end
  return orders
end

local function main()
  local shop = Shop.new("Randy's Teas")
  for i, tea in ipairs(prices) do
    shop:add(tea, 2.5 + i, 10)
  end
  local total = 0
  for _, order in ipairs(load_orders("orders.json")) do
    local done, problem = shop:sell(order.tea, order.count)
    if done then
      total = total + 1
    else
      print("Could not sell " .. order.tea .. ": " .. problem)
      goto continue
    end
    save(format("%s x%d", order.tea, order.count))
    ::continue::
  end
  local tries = 3
  repeat
    tries = tries - 1
  until tries == 0
  while total > 100 do
    total = total // 2
  end
  print(shop:report())
  print(format("Sold %d orders for %.2f", total, round(shop.sold)))
end

main()
