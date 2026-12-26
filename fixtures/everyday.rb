#!/usr/bin/env ruby
# frozen_string_literal: true

# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
# ============================================================

require "json"
require_relative "printer"

TAX_RATE = 0.19
COLORS = %w[green black white].freeze

# Keeps what the shop sells.
module Shop
  class OutOfStock < StandardError; end

  # One kind of tea on the shelf.
  class Tea
    attr_reader :name, :price
    attr_accessor :count

    def initialize(name, price, count = 0)
      @name = name
      @price = price
      @count = count
    end

    def available?
      @count > 0
    end

    def to_s
      "#{name}: #{price} (#{count} left)"
    end
  end

  class Store
    def initialize
      @teas = {}
      @sold = 0
    end

    def add(tea)
      raise ArgumentError, "a tea needs a name" if tea.name.empty?

      @teas[tea.name] = tea
    end

    def sell(name, wanted: 1)
      tea = @teas.fetch(name, nil)
      return false unless tea

      if tea.count < wanted
        raise OutOfStock, "only #{tea.count} left"
      elsif wanted > 10
        puts "That is a large order"
      end
      tea.count -= wanted
      @sold += wanted
      true
    end

    def report
      lines = @teas.values.select(&:available?).map { |tea| tea.to_s }
      lines.sort.join("\n")
    end

    def total
      @teas.values.sum { |tea| tea.price * tea.count }
    end

    def label(size)
      case size
      when 0 then "empty"
      when 1..5 then "few"
      else "many"
      end
    end

    def save(path)
      File.write(path, JSON.generate(sold: @sold, total: total))
    rescue IOError => e
      warn "could not save: #{e.message}"
      false
    ensure
      puts "done"
    end
  end
end

def main
  store = Shop::Store.new
  COLORS.each_with_index do |color, i|
    tea = Shop::Tea.new(color, 3.5 + i, 4)
    store.add(tea)
  end

  orders = ARGV.map { |text| text.to_i }
  orders.each do |count|
    next if count <= 0

    begin
      store.sell("green", wanted: count)
    rescue Shop::OutOfStock => error
      puts error.message
      break
    end
  end

  attempts = 3
  attempts -= 1 while attempts > 0
  puts store.report
  puts "Value: #{store.total * (1 + TAX_RATE)}"
  store.save("sales.json")
end

main if __FILE__ == $0
