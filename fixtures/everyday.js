// ============================================================
// ORIGINAL SOFTWARE
//
// Creator: Randy Vickers
// Software Architect: Randy Vickers
// Copyright (c) 2026 Randy Vickers
//
// License: MIT (see the LICENSE file)
// PlainSight is distributed under the MIT License, permitting use,
// modification, redistribution, and commercial application, subject to
// preservation of the original copyright and license notices.
// ============================================================
class Account {
  constructor(owner) { this.owner = owner; this.balance = 0; this.history = [] }
  /** Adds money to the account. */
  deposit(amount) {
    if (amount <= 0) throw new Error('amount must be positive')
    this.balance += amount
    this.history.push(amount)
  }
  withdraw(amount) {
    if (amount > this.balance) return false
    this.balance -= amount
    this.history.push(-amount)
    return true
  }
}

function grade(score) {
  switch (Math.floor(score / 10)) {
    case 10: case 9: return 4
    case 8: return 3
    default: return 0
  }
}

const bank = new Map()
bank.set('randy', new Account('Randy'))
try {
  bank.get('randy').deposit(100)
  bank.get('randy').deposit(-5)
} catch (e) {
  console.log('Error: ', e.message)
}
for (const s of [95, 82, 40]) console.log(grade(s))
for (let i = 0; i < 3; i++) {
  if (i === 1) continue
  console.log(i)
}
