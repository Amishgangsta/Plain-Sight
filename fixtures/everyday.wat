;; ============================================================
;; ORIGINAL SOFTWARE
;;
;; Creator: Randy Vickers
;; Software Architect: Randy Vickers
;; Copyright (c) 2026 Randy Vickers
;;
;; License: MIT (see the LICENSE file)
;; PlainSight is distributed under the MIT License, permitting use,
;; modification, redistribution, and commercial application, subject to
;; preservation of the original copyright and license notices.
;; ============================================================
;; A small shop: prices in memory, a running total, and a receipt.
(module
  (import "console" "log" (func $log (param i32 i32)))
  (import "console" "number" (func $show (param i32)))

  (memory (export "memory") 1 4)
  (global $total (mut i32) (i32.const 0))
  (global $tax i32 (i32.const 19))
  (table 2 funcref)
  (elem (i32.const 0) $full $half)
  (type $discount (func (param i32) (result i32)))
  (data (i32.const 0) "Receipt")
  (data (i32.const 16) "Sold out")

  ;; The price of an item, read from the list that starts at byte 64.
  (func $price (param $item i32) (result i32)
    (i32.load offset=64
      (i32.mul (local.get $item) (i32.const 4))))

  (func $full (type $discount) (param $cents i32) (result i32)
    local.get $cents)

  (func $half (type $discount) (param $cents i32) (result i32)
    local.get $cents
    i32.const 2
    i32.div_u)

  ;; Adds the tax to an amount.
  (func $with_tax (param $net i32) (result i32)
    local.get $net
    local.get $net
    global.get $tax
    i32.mul
    i32.const 100
    i32.div_s
    i32.add)

  ;; Adds up the prices of the first items.
  (func $sum (param $count i32) (result i32)
    (local $i i32)
    (local $sum i32)
    (block $done
      (loop $next
        (br_if $done (i32.ge_s (local.get $i) (local.get $count)))
        (local.set $sum
          (i32.add (local.get $sum) (call $price (local.get $i))))
        (local.set $i (i32.add (local.get $i) (i32.const 1)))
        (br $next)))
    local.get $sum)

  (func $sell (export "sell") (param $count i32) (param $member i32) (result i32)
    (local $amount i32)
    local.get $count
    i32.eqz
    if
      i32.const 16
      i32.const 8
      call $log
      i32.const 0
      return
    end
    local.get $count
    call $sum
    local.set $amount
    ;; members pay through the second entry of the table
    local.get $amount
    local.get $member
    i32.const 0
    i32.ne
    call_indirect (type $discount)
    call $with_tax
    local.set $amount
    global.get $total
    local.get $amount
    i32.add
    global.set $total
    local.get $amount)

  (func $setup
    (local $i i32)
    loop $fill
      local.get $i
      i32.const 4
      i32.mul
      local.get $i
      i32.const 25
      i32.mul
      i32.store offset=64
      local.get $i
      i32.const 1
      i32.add
      local.tee $i
      i32.const 10
      i32.lt_u
      br_if $fill
    end)

  (func (export "kind") (param $code i32) (result i32)
    block $other
      block $book
        block $tea
          local.get $code
          br_table $tea $book $other
        end
        i32.const 7
        return
      end
      i32.const 8
      return
    end
    i32.const 9)

  (func $main (export "_start")
    i32.const 0
    i32.const 7
    call $log
    (call $show (call $sell (i32.const 3) (i32.const 1))))

  (start $setup))
