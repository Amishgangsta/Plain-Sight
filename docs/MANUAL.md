<!--
============================================================
ORIGINAL SOFTWARE

Creator: Randy Vickers
Software Architect: Randy Vickers
Copyright (c) 2026 Randy Vickers

License: MIT (see the LICENSE file)
PlainSight is distributed under the MIT License, permitting use,
modification, redistribution, and commercial application, subject to
preservation of the original copyright and license notices.
============================================================
-->

# PlainSight manual

[Back to the front page](../README.md)

**PlainSight reads source code and tells you, line by line in everyday words, what it does.** The original code stays beside the explanation, and every sentence leads back to the line it came from.

![A C++ function explained on the left, with its code on the right](images/side-by-side.png)

- It reads **35 kinds of file**, from C++ and Python to COBOL, SQL, YAML, browser recordings and assembly.
- It explains them in **ten languages**.
- It works on your own computer. It never runs the code it reads and never changes your files.
- It does not guess. A line it cannot explain is marked **Not explained**.

A short example. This C++ code:

```cpp
bool withdraw(double amount) {
    if (amount > balance_) return false;
    balance_ -= amount;
    history_.push_back(-amount);
    return true;
}
```

```text
L30  If amount is greater than this object’s balance
L30      Leave this function and return false
L31  Subtract amount from this object’s balance
L32  Add negative amount to the end of this object’s history
L33  Leave this function and return true
```

The second block is what PlainSight says about the first. `L30` means line 30 of the file. Every explanation shown in this document is PlainSight's own output, nearly always for a sample file in this repository.

## Contents

1. [Install and start](#install-and-start)
2. [The window](#the-window)
3. [The nine views](#the-nine-views)
4. [What each step means](#what-each-step-means)
5. [The Purpose box](#the-purpose-box)
6. [What it reads](#what-it-reads)
7. [An example of every kind of file](#an-example-of-every-kind-of-file)
8. [Network recordings](#network-recordings)
9. [Code it cannot explain, and damaged files](#code-it-cannot-explain-and-damaged-files)
10. [Whole projects](#whole-projects)
11. [Ten languages](#ten-languages)
12. [Asking Claude or Codex](#asking-claude-or-codex)
13. [The command line](#the-command-line)
14. [Privacy and safety](#privacy-and-safety)
15. [Limits](#limits)
16. [The desktop app](#the-desktop-app)
17. [File Lens](#file-lens)
18. [Tests](#tests)
19. [How it is built](#how-it-is-built)
20. [Licence](#licence)

[GUIDE.md](../GUIDE.md) is a two-minute version for people who only want to use the app.

## Install and start

These steps are for Linux. To make a desktop app for Linux, Windows or macOS that needs nothing else installed, see [The desktop app](#the-desktop-app).

First get the source:

```sh
git clone https://github.com/Amishgangsta/Plain-Sight.git
cd Plain-Sight
```

You need Python 3.11 or newer with `python3-venv`, `g++`, Chrome or Chromium, and Zenity for the file dialogs. Reading JavaScript also needs Node.js 16 or newer. No account is needed.

```sh
./install.sh
```

This sets up PlainSight's own Python environment, adds a menu entry and pins PlainSight to the taskbar (Cinnamon, or GNOME's dash, if their settings allow it). Run it again after `git pull`.

To run it without a menu entry:

```sh
./install.sh --no-menu
./plainsight
```

Without a path, PlainSight opens a small recording example. Give it a file or a folder to open your own code:

```sh
./plainsight fixtures/everyday.py
./plainsight fixtures/project
```

If your browser is somewhere unusual, put its path in `CHROME_BIN`.

### Open a folder from the file manager

Starting with 1.5.0, a Linux file manager can hand a folder to PlainSight. Right-click the folder and pick **PlainSight** from the full list of programs, called **Other Application** in some file managers. The folder opens as a project if it holds at least one file PlainSight can read.

The Debian package, the AppImage, and `./install.sh` do not list folders. Installing PlainSight does not take folders over from your file manager. An AppImage needs a menu entry first, which an AppImage manager can add.

## The window

- **Open file** and **Open folder** choose what to read.
- **Find files or functions** filters the lists below it. In a network recording it also searches the text of every answer.
- **Files** lists every file PlainSight can read in the folder. **Functions** (or **Sections**, for data and page files) lists the parts of the open file.
- **Index project** reads the whole folder, so that links between files can be followed.
- **Recording example** opens the built-in example again.
- **Languages** changes the language of the window, of the reports and of the AI answers.
- **Updates** turns the daily check for a new version on or off, and **Check now** asks once. It is in the desktop app only.
- **Reload** reads the file again after you have changed it.

The bar at the bottom shows the number of lines and functions, and the file's SHA-256 fingerprint.

## The nine views

The pictures show the built-in example, [`demo/recording.cpp`](../demo/recording.cpp), unless another file is named.

### Side by side

The explanation on the left, the code on the right. Click a step and its line lights up. This is the picture at the top of this page.

### Plain English

Only the explanation, step by step.

![Plain English view](images/plain-english.png)

### User manual

The purpose first, then what the function does and why its checks matter, where the program uses it, and what it calls.

![User manual view](images/user-manual.png)

### Source

Only the original code. PlainSight never edits it.

![Source view](images/source.png)

### Classes

Each data type, what its objects store, and which functions use each value. This is [`fixtures/everyday.cpp`](../fixtures/everyday.cpp).

![Classes view](images/classes.png)

### Flowchart

What calls a function, what it calls, and its decisions as a map. This is [`fixtures/project`](../fixtures/project) after **Index project**.

![Flowchart view](images/flowchart.png)

### Ask

Questions about the code, answered on your computer without any AI. It understands questions such as:

- Why is this function here?
- Where does it start?
- What calls this?
- What can fail?
- Which buttons are connected?

![Ask view with the question What can fail?](images/ask.png)

### Edit preview

Try a change in a C++ or JavaScript function and see the difference. Write it as `Change "old text" to "new text"`. The old text must occur exactly once in the function. PlainSight checks that the changed code can still be read, and you can download a changed copy. **Your own file is never written.**

![Edit preview showing a difference](images/edit-preview.png)

The check does not compile or run the changed code.

### Report

A summary of one file or of the indexed project, to save as text or to print as a PDF.

![Report view](images/report.png)

## What each step means

Each step has a line number, a coloured label and a sentence. Steps inside a check or a loop are indented.

| Label | Meaning |
|---|---|
| Prepare | Something is set up: a value, a function, a file that is brought in |
| Action | Something is done |
| Check, Else | A decision, and what happens otherwise |
| Guard | A check that must hold for the rest to go on |
| Branch, Case | A choice between several cases |
| Loop | Steps that are repeated |
| Return | The function ends and gives something back |
| Exit | The code stops, raises an error, or leaves or restarts a loop |
| Try, Catch | Steps that may fail, and what happens if they do |
| Setting, List, Group, Show | Used for data and pages: a value, a list, a group, something visible |
| Review | A line PlainSight could not explain |

Network recordings have labels of their own, such as Request, Answer, Decoded, Address and Missing.

## The Purpose box

Above the steps, a box says what the function is for. Its label tells you where that came from:

| Label | Meaning |
|---|---|
| Source pattern | Worked out from what the code does |
| Source structure | Worked out from how a class is built |
| Source comment | The programmer's own comment, which can be out of date |
| Inferred from name | Only a hint from the function's name |
| Unknown | PlainSight found no reliable explanation and says so |

The purpose is worked out from the code for C++ only. For other languages the box shows the programmer's comment, where there is one.

In C++, PlainSight recognizes common jobs whatever the names are and however the loop is written. These examples come from [`bench/holdout/holdout.cpp`](../bench/holdout/holdout.cpp):

| Job | What PlainSight says |
|---|---|
| Counting | Counts the orders whose “paid” flag is set. It returns 0 if there are none. |
| Adding up | Adds up the amount of all the orders. It returns 0 if there are none. |
| Smallest value | Returns the smallest value in the list. It starts from the first one, so the list must not be empty. |
| Is there any? | Returns true if any order has its “paid” flag not set, stopping at the first one found. Otherwise it returns false. |
| Are they all? | Returns true only if every order has its “paid” flag set. It returns false at the first order that does not. |
| Finding | Finds the first order whose id equals id and returns a pointer to it, or a null pointer if there is none. |
| Looking up | Looks up name in prices and returns the stored value, or -1 if name is not there. |
| Keeping within limits | Keeps v between 0 and 11: values below 0 become 0, values above 11 become 11, and the rest stay the same. |

## What it reads

| Kind of file | Endings | Sample in this repository |
|---|---|---|
| [C++](#c) | `.cpp`, `.cc`, `.cxx`, `.c++`, `.hpp`, `.hh`, `.hxx`, `.h`, `.ipp`, `.inl`, `.tpp` | [`everyday.cpp`](../fixtures/everyday.cpp) |
| [C](#c-1) | `.c`, `.h` | [`everyday.c`](../fixtures/everyday.c) |
| [C#](#c-2) | `.cs`, `.csx` | [`everyday.cs`](../fixtures/everyday.cs) |
| [Java](#java) | `.java` | [`everyday.java`](../fixtures/everyday.java) |
| [JavaScript](#javascript) | `.js` | [`everyday.js`](../fixtures/everyday.js) |
| [TypeScript](#typescript) | `.ts`, `.mts`, `.cts`, `.tsx` | [`everyday.ts`](../fixtures/everyday.ts) |
| [Python](#python) | `.py`, `.pyw`, `.pyi` | [`everyday.py`](../fixtures/everyday.py) |
| [Go](#go) | `.go` | [`everyday.go`](../fixtures/everyday.go) |
| [Rust](#rust) | `.rs` | [`everyday.rs`](../fixtures/everyday.rs) |
| [Kotlin](#kotlin) | `.kt`, `.kts` | [`everyday.kt`](../fixtures/everyday.kt) |
| [Swift](#swift) | `.swift` | [`everyday.swift`](../fixtures/everyday.swift) |
| [Objective-C](#objective-c) | `.m`, `.mm`, `.h` | [`everyday.mm`](../fixtures/everyday.mm) |
| [Dart](#dart) | `.dart` | [`everyday.dart`](../fixtures/everyday.dart) |
| [PHP](#php) | `.php`, `.phtml` | [`everyday.php`](../fixtures/everyday.php) |
| [Ruby](#ruby) | `.rb`, `.rake` | [`everyday.rb`](../fixtures/everyday.rb) |
| [Lua](#lua) | `.lua` | [`everyday.lua`](../fixtures/everyday.lua) |
| [R](#r) | `.r` | [`everyday.r`](../fixtures/everyday.r) |
| [MATLAB](#matlab) | `.m` | [`everyday.m`](../fixtures/everyday.m) |
| [Visual Basic .NET](#visual-basic-net) | `.vb` | [`everyday.vb`](../fixtures/everyday.vb) |
| [Visual Basic 6](#visual-basic-6) | `.bas`, `.cls`, `.frm`, `.ctl` | [`everyday.bas`](../fixtures/everyday.bas) |
| [COBOL](#cobol) | `.cob`, `.cbl`, `.cpy` | [`everyday.cob`](../fixtures/everyday.cob) |
| [Bash](#bash) | `.sh`, `.bash` | [`everyday.sh`](../fixtures/everyday.sh) |
| [PowerShell](#powershell) | `.ps1`, `.psm1`, `.psd1` | [`everyday.ps1`](../fixtures/everyday.ps1) |
| [SQL](#sql) | `.sql` | [`everyday.sql`](../fixtures/everyday.sql) |
| [HTML](#html) | `.html`, `.htm`, `.xhtml` | [`everyday.html`](../fixtures/everyday.html) |
| [CSS](#css) | `.css` | [`everyday.css`](../fixtures/everyday.css) |
| [XML](#xml) | `.xml`, `.xsd`, `.xsl`, `.xslt`, `.svg`, `.plist` | [`everyday.xml`](../fixtures/everyday.xml) |
| [YAML](#yaml) | `.yaml`, `.yml` | [`everyday.yaml`](../fixtures/everyday.yaml) |
| [TOML](#toml) | `.toml` | [`everyday.toml`](../fixtures/everyday.toml) |
| [JSON](#json) | `.json` | [`settings.json`](../fixtures/settings.json) |
| [HAR](#har) | `.har` | [`recording.har`](../fixtures/recording.har) |
| [Assembly](#assembly) | `.s`, `.asm`, `.nasm` | [`everyday-x86.s`](../fixtures/everyday-x86.s) |
| [Smali](#smali) | `.smali` | [`everyday.smali`](../fixtures/everyday.smali) |
| [WebAssembly](#webassembly) | `.wat`, `.wasm` | [`everyday.wat`](../fixtures/everyday.wat) |
| [LLVM IR](#llvm-ir) | `.ll` | [`everyday.ll`](../fixtures/everyday.ll) |

Some endings belong to several languages: `.h` can be C, C++ or Objective-C, and `.m` can be MATLAB or Objective-C. PlainSight looks at the text of the file to decide. A compiled WebAssembly file (`.wasm`) is first turned into its text form.

## An example of every kind of file

Each sample file in [`fixtures`](../fixtures) contains much more than the part shown here. Open one with, for example, `./plainsight fixtures/everyday.go`.

### C++

```cpp
bool withdraw(double amount) {
    if (amount > balance_) return false;
    balance_ -= amount;
    history_.push_back(-amount);
    return true;
}
```

```text
L30  If amount is greater than this object’s balance
L30      Leave this function and return false
L31  Subtract amount from this object’s balance
L32  Add negative amount to the end of this object’s history
L33  Leave this function and return true
```

### C

```c
static int add(const char *name, int count)
{
    item *it = malloc(sizeof *it);
    if (it == NULL)
        return -1;
    strncpy(it->name, name, sizeof it->name - 1);
    it->count = count;
    it->next = first;
    first = it;
    return 0;
}
```

```text
L34  Set it to new memory, as many bytes as the size of *it
L35  If it is not set
L36      Return -1
L37  Copy at most ((the size of it->name) minus 1) characters of the text name into it’s name
L38  Set it’s count to count
L39  Set it’s next to first
L40  Set first to it
L41  Return 0
```

### C#

```csharp
public string Label(Item item) => item.Price switch
{
    > 100 => "expensive",
    0 => "free",
    _ => $"{item.Name}: {item.Price:C}"
};
```

```text
L56  Return the outcome of the case chosen below using item’s Price
L58      Case more than 100
L58          The outcome of this case is "expensive"
L59      Case 0
L59          The outcome of this case is "free"
L60      If no case matches
L60          The outcome of this case is the text item’s Name then ": " then item’s Price
```

### Java

```java
public void add(Item item) {
    if (item == null || item.count() <= 0) {
        throw new IllegalArgumentException("nothing to add");
    }
    stock.merge(item.name(), item.count(), Integer::sum);
}
```

```text
L41  If item is not set or the result of calling count on item is at most 0
L42      Stop Shop.add and raise a new IllegalArgumentException using "nothing to add"
L44  Call merge on stock with the result of calling name on item, the result of calling count on item and the function Integer::sum
```

### JavaScript

```javascript
deposit(amount) {
  if (amount <= 0) throw new Error('amount must be positive')
  this.balance += amount
  this.history.push(amount)
}
```

```text
L17  If amount is at most 0
L17      Stop Account.deposit and raise the error "amount must be positive"
L18  Add amount to this object’s balance
L19  Add amount to the end of this object’s history
```

### TypeScript

```typescript
add(item: T): this {
  if (!item.name) throw new Error("a name is needed");
  this.items.set(item.name, item);
  return this;
}
```

```text
L40  If item’s name is not set
L40      Stop Store.add and raise a new Error using "a name is needed"
L41  Call set on this object’s items with item’s name and item
L42  Return this object
```

### Python

```python
async def send(self, client):
    async with client.session() as session:
        async for reply in session.replies():
            print(reply)
        result = await session.post("/orders", data=self.orders, timeout=5)
    return result.ok
```

```text
L48  Use the following for the next steps, waiting for it to open and close: session set to the result of calling session on client
L49      For each reply in the result of calling replies on session, waiting for each one
L50          Print reply
L51      Set result to the result of waiting for the result of calling post on session with "/orders", data set to this object’s orders and timeout set to 5
L52  Return result’s ok
```

### Go

```go
func (s *Shop) Add(name string, count int) error {
	if count <= 0 {
		return errEmpty
	}
	s.Lock()
	defer s.Unlock()
	s.stock[name] += count
	return nil
}
```

```text
L49  If count is at most 0
L50      Return errEmpty
L52  Lock this object, waiting until it is free
L53  When this function ends, however it ends: unlock this object
L54  Add count to the entry at name in this object’s stock
L55  Return nothing (nil)
```

### Rust

```rust
fn add(&mut self, item: Item) -> Result<(), String> {
    if item.name.is_empty() {
        return Err(String::from("a name is needed"));
    }
    self.stock.insert(item.name.clone(), item);
    Ok(())
}
```

```text
L48  If item’s name is empty
L49      Return the error "a name is needed" as text
L51  Put item into this object’s stock at a copy of item’s name
L52  Return success
```

### Kotlin

```kotlin
fun total(prices: List<Double>): Int {
    var sum = 0.0
    prices.forEach { sum += it }
    return sum.roundToInt()
}
```

```text
L80  Set sum to 0.0 (it may change later)
L81  For each item (called it) in prices
L81      Add it to sum
L82  Return sum rounded to a whole number
```

### Swift

```swift
func add(_ item: Item) {
    guard item.count > 0 && !item.name.isEmpty else { return }
    items[item.name] = item
}
```

```text
L48  Unless item’s count is greater than 0 and item’s name is not empty
L48      Leave this function
L49  Set the entry at item’s name in items to item
```

### Objective-C

```objc
- (instancetype)initWithOwner:(NSString *)owner {
    if (self = [super init]) {
        _owner = [owner copy];
        _stock = [NSMutableDictionary dictionary];
    }
    return self;
}
```

```text
L36  Set this object to the setup of the class this one is based on. If that gave an object
L37      Set this object’s _owner to a copy of owner
L38      Set this object’s _stock to an empty group
L40  Return this object
```

### Dart

```dart
Item? find(String name) {
  for (final item in items) {
    if (item.name == name) return item;
  }
  return null;
}
```

```text
L57  For each item in items
L58      If item’s name equals name
L58          Return item
L60  Return nothing (null)
```

### PHP

```php
public function add(string $name, int $count = 1): void
{
    if ($count <= 0) {
        throw new InvalidArgumentException('nothing to add');
    }
    $this->stock[$name] = ($this->stock[$name] ?? 0) + $count;
}
```

```text
L36  If $count is at most 0
L37      Stop Shop.add and raise a new InvalidArgumentException using "nothing to add"
L39  Set the entry at $name in this object’s stock to (the entry at $name in this object’s stock or, if that is missing, 0) plus $count
```

### Ruby

```ruby
def add(tea)
  raise ArgumentError, "a tea needs a name" if tea.name.empty?

  @teas[tea.name] = tea
end
```

```text
L54  If (the result of calling name on tea) is empty
L54      Stop Shop.Store.add and raise a new ArgumentError using "a tea needs a name"
L56  Set the entry at (the result of calling name on tea) in this object’s teas to tea
L56  Return the entry at (the result of calling name on tea) in this object’s teas
```

### Lua

```lua
function Shop:add(tea, price, count)
  if not tea or tea == "" then
    error("a tea needs a name")
  end
  self.stock[tea] = { price = price, count = count or 1 }
end
```

```text
L33  If tea is not set or tea equals ""
L34      Stop Shop.add and raise "a tea needs a name"
L36  Set the entry at tea in this object’s stock to a group with price set to price and count set to (count or, if that is missing or false, 1)
```

### R

```r
to_order <- function(stock) {
  stock |>
    filter(count < low_stock) |>
    arrange(count) |>
    select(name, count)
}
```

```text
L65  Return the result of 3 calls in a row on stock, listed below
L66      Keep only the rows where count is less than low_stock
L67      Sort the rows by count
L68      Keep only the columns name and count
```

### MATLAB

```matlab
function stock = sell(stock, tea)
% Take one cup of a tea out of the stock.
    stock.count(tea) = stock.count(tea) - 1;
    stock.sold = stock.sold + 1;
end
```

```text
L53  Set what is at tea in stock’s count to (what is at tea in stock’s count) minus 1
L54  Set stock’s sold to stock’s sold plus 1
```

### Visual Basic .NET

```vbnet
Public Function Total(Optional discount As Decimal = 0) As Decimal
    Dim sum As Decimal = 0
    For Each pair In _items
        sum += pair.Value * (1 + Tax)
    Next
    Return sum - discount
End Function
```

```text
L58  Set sum to 0
L59  For each pair in _items
L60      Add pair’s Value times (1 plus Tax) to sum
L62  Return sum minus discount
```

### Visual Basic 6

```vb
Public Function TotalValue() As Currency
    Dim i As Long, Total As Currency
    For i = 1 To ItemCount
        Total = Total + Items(i).Price * Items(i).Count
    Next i
    TotalValue = Total * (1 + TaxRate)
End Function
```

```text
L50  Make the variables i (large whole number) and Total (amount of money)
L51  For each i from 1 to ItemCount
L52      Add (Price of the entry at i in Items) times Count of the entry at i in Items to Total
L54  Set what TotalValue gives back to Total times (1 plus TaxRate)
```

### COBOL

```cobol
SHOW-TOTAL.
    MOVE WS-TOTAL TO WS-SHOWN
    DISPLAY "Orders: " WS-ORDERS
    DISPLAY "Total: " FUNCTION TRIM(WS-SHOWN)
    CALL "SAVE-TOTAL" USING BY CONTENT WS-TOTAL
        ON EXCEPTION
            DISPLAY "The total was not saved"
    END-CALL.
```

```text
L96   Set WS-SHOWN to WS-TOTAL
L97   Print "Orders: " then WS-ORDERS
L98   Print "Total: " then WS-SHOWN without spaces around it
L99   Run the program "SAVE-TOTAL" with a copy of WS-TOTAL
L100  If it fails
L101      Print "The total was not saved"
```

![A COBOL paragraph beside its explanation](images/cobol.png)

### Bash

```bash
show_orders() {
    for tea in "${orders[@]}"; do
        echo "- ${tea^}"
    done
    echo "Orders: ${#orders[@]}, total: $total"
}
```

```text
L70  For each tea in orders
L71      Print the text "- " then tea with a capital first letter
L73  Print the text "Orders: " then the number of items in orders then ", total: " then total
```

### PowerShell

```powershell
function Get-Total($items) {
    $total = 0
    foreach ($item in $items) {
        if ($item.Amount -lt 1) { continue }
        $total += $item.Amount * $item.Price
    }
    return [Math]::Round($total, 2)
}
```

```text
L65  Set total to 0
L66  For each item in items
L67      If item’s Amount is less than 1
L67          Skip to the next loop round
L68      Add item’s Amount times item’s Price to total
L70  Return total rounded to 2 decimal places
```

### SQL

```sql
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    total NUMERIC(10, 2) CHECK (total >= 0),
    paid BOOLEAN DEFAULT FALSE
);
```

```text
L19  Make the table orders
L20      id: whole number, identifies each row
L21      customer_id: whole number, must be filled in, must exist as id in customers; deleted together with it
L22      total: number with up to 10 digits, 2 of them decimals, must meet this: total is at least 0
L23      paid: yes or no, starts as false
```

### HTML

```html
<main>
  <h1>Our tea</h1>
  <p>Fresh every <b>morning</b>.</p>
  <img src="tea.jpg" alt="A cup of tea">
  <form action="/order" method="post">
    <label for="kind">Kind</label>
    <select id="kind" name="kind"><option selected>Green</option><option>Black</option></select>
    <input type="number" name="count" min="1" max="9" required>
    <button type="submit" onclick="count()">Order</button>
  </form>
  <table>
    <tr><th>Tea</th><th>Price</th></tr>
    <tr><td>Green</td><td class="price">3</td></tr>
  </table>
</main>
```

```text
L30  The main part
L31      A main heading: "Our tea"
L32      A paragraph: "Fresh every morning."
L33      The picture tea.jpg, described as "A cup of tea"
L34      A form, sent to /order, with the method post
L35          The label of kind: "Kind"
L36          A choice list, sent under the name kind, with the id kind
L36              A choice, already chosen: "Green"
L36              A choice: "Black"
L37          A number field, sent under the name count, must be filled in, with min set to "1" and max set to "9"
L38          A button that sends the form: "Order"
L38              When it is clicked
L38                  Call count
L40      A table
L41          A table row: Tea | Price
L42          A table row
L42              A table cell: "Green"
L42              A table cell, with the class price: "3"
```

### CSS

```css
.card, .card > h2 {
  display: flex;
  padding: 10px 20px;
  border: 1px solid var(--accent);
  border-radius: 8px;
}
```

```text
L28  Its contents stand next to or below each other and share the space
L29  Space inside its edge: 10px 20px
L30  Border: 1px solid var(--accent)
L31  Rounded corners: 8px
```

### XML

```xml
<categories>
  <category id="tea">Tea &amp; herbs</category>
  <category id="cups">Cups</category>
</categories>
```

```text
L39  categories is a list of 2 entries
L40      category is set to "Tea & herbs", its id is "tea"
L41      category is set to "Cups", its id is "cups"
```

### YAML

```yaml
defaults: &standard
  currency: EUR
  tax: 0.19
  languages: [en, de]
  rounding: {places: 2, upwards: false}
```

```text
L38  defaults is a group of 4 settings (marked standard, to be used again)
L39      currency is set to "EUR"
L40      tax is set to 0.19
L41      languages is a list of 2 entries
L41          Entry: "en"
L41          Entry: "de"
L42      rounding is a group of 2 settings
L42          places is set to 2
L42          upwards is set to off (false)
```

### TOML

```toml
[opening]
days = ["Monday", "Tuesday", "Friday"]
from = 09:00:00
until = 18:30:00
closed_on_holidays = true
```

```text
L21  opening is a group of 4 settings
L22      days is a list of 3 entries
L22          Entries 1 to 3: "Monday", "Tuesday" and "Friday"
L23      from is set to the time 09:00:00
L24      until is set to the time 18:30:00
L25      closed_on_holidays is set to on (true)
```

### JSON

```json
{
  "name": "demo",
  "servers": [
    {"address": "10.0.0.1", "port": 80},
    {"address": "10.0.0.2", "port": 81},
    {"address": "10.0.0.3", "port": 82},
    {"address": "10.0.0.4", "port": 83}
  ],
  "debug": false,
  "home": "https://example.com"
}
```

```text
L2   “name” is set to “demo”
L3   “servers” is a list of 4 items, each with “address” and “port”
L9   “debug” is set to off (false)
L10  “home” is set to the web address “https://example.com”
```

![A settings file beside its explanation](images/settings-file.png)

### HAR

See [Network recordings](#network-recordings).

### Assembly

```asm
    .type   count_out, @function
count_out:
    pushl   %esi
    movl    8(%esp), %esi
    movl    12(%esp), %ecx
    xorl    %eax, %eax
    xorl    %edx, %edx
.Lloop:
    cmpl    %ecx, %edx
    jge     .Ldone
    cmpb    $1, (%esi,%edx,1)
    jne     .Lskip
    incl    %eax
.Lskip:
    incl    %edx
    jmp     .Lloop
.Ldone:
    popl    %esi
    ret
    .size   count_out, .-count_out
```

```text
L65  Mark count_out as a function
L67  Save esi on the stack
L68  Set esi to the 4 bytes of memory at esp+8
L69  Set ecx to the 4 bytes of memory at esp+12
L70  Set eax to 0
L71  Set edx to 0
L72  The part below is called .Lloop
L73  If edx is at least ecx, continue at the part called .Ldone
L75  If the byte of memory at esi+edx is not equal to 1, continue at the part called .Lskip
L77  Increase eax by one
L78  The part below is called .Lskip
L79  Increase edx by one
L80  Continue at the part called .Lloop
L81  The part below is called .Ldone
L82  Put back esi from the stack
L83  Leave this function
L84  A note for tools that examine the program: “.size count_out, .-count_out”
```

### Smali

```smali
.method public constructor <init>()V
    .registers 2

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    const/4 v0, 0x0

    iput v0, p0, Lcom/example/shop/Till;->total:I

    return-void
.end method
```

```text
L27  Marked as: open to all code
L28  Places set aside for values: 2
L30  Start with the setup of the class this one is based on
L32  Set v0 to 0
L34  Set this object’s total to v0
L36  Leave this function
```

### WebAssembly

```wasm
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
```

```text
L52  Set up i, a whole number that starts at 0
L53  Set up sum, a whole number that starts at 0
L54  The steps below form the part called done
L55      A loop called next: it goes round again only where a step below says so
L56          If i is at least count, leave the part called done
L57          Add the result of calling price with i to sum
L59          Add 1 to i
L60          Start the next round of the loop next
L61  Return sum
```

### LLVM IR

```llvm
define internal ptr @make_item(ptr noundef %name, i32 noundef %count) #0 {
entry:
  %item = call ptr @malloc(i64 noundef 24)
  store ptr %name, ptr %item, align 8
  %count.addr = getelementptr inbounds %struct.item, ptr %item, i32 0, i32 1
  store i32 %count, ptr %count.addr, align 8
  ret ptr %item
}
```

```text
L36  Takes %name (an address) and %count (a whole number of 32 bits). Gives back an address. Only code in this file can use it
L37  The part below is called entry
L38  Set %item to new memory, as many bytes as 24
L39  Store %name at %item
L40  Set %count.addr to the address of field 1 of what is at %item (%struct.item) (not valid if it leaves the block of memory it starts in)
L41  Store %count at %count.addr
L42  Return %item
```

## Network recordings

A HAR file is a recording of everything a web page asked for and got, made by a browser or by File Lens (`network.har`). PlainSight reads version 1.2 and later, up to 1 GB. This is [`fixtures/recording.har`](../fixtures/recording.har):

![A network recording](images/network-recording.png)

It starts with a summary:

```text
L2  6 entries (requests and their answers) to 3 servers.
L3  Text answers: 3, of them 2 stored base64-encoded and decoded here.
L4  Pictures, videos, fonts and other non-text answers: 1 (named with their size, not shown).
L5  Answers the recording did not keep: 1. Requests with no answer at all: 1.
L6  Entry numbers count from 1. The index in brackets counts from 0, as programs number the entries list.
```

**Every web address found inside the answers** is listed in one place, videos first:

```text
L9   vid.example.com: 2 addresses inside the answers
L10      https://vid.example.com/v1?exp=1&sig=AB, first in entry 1
L11      https://vid.example.com/v2?exp=1&sig=CD, first in entry 1
L12  example.com: 1 address inside the answers
L13      https://example.com/x, first in entry 4
```

**Each request has its own section.** Answers stored in base64 are decoded, so they can be read:

```text
L16  Asked api.example.com for /trpc/generate.getAllGeneratedMedia (GET).
L17  The server answered 200 with JSON, 288 bytes.
L18  The answer is stored base64-encoded in the file. PlainSight decoded it to show it.
L19  The answer's text: lines 19 to 59.
L19  2 web addresses inside the answer, 2 video addresses.
```

**What is missing is said plainly:**

```text
L84  Asked api.example.com for /gone (GET).
L85  The server answered 200 with JSON.
L86  The recording notes: not saved: the capture reached its size limit.
L87  The recording did not keep this answer.
```

An answer that comes back several times is shown once and named at each repeat. Pictures, videos and fonts are named with their size. The first 20,000 characters of each script or style sheet are shown. Type part of a web address in the filter box to find every request whose answer contains it.

## Code it cannot explain, and damaged files

A damaged file is still read as far as possible. The broken part is named and the rest is explained. Here the `:` is missing in line 3:

```python
def total(items):
    sum = 0
    for i in items
        sum += i
    return sum
```

```text
Notice: Line 3: this part could not be read as Python.
L1  Define the function total
L2  Set sum to 0
L3  Not explained: “for i in items sum += i”
L5  Return sum
```

Assembly for a processor PlainSight does not know is never read as if it were x86 or ARM:

```asm
f:
  mflr 0
  stwu 1, -16(1)
  stw 0, 20(1)
  lwz 0, 20(1)
  mtlr 0
  addi 1, 1, 16
  blr
```

```text
Notice: This file is written for a processor PlainSight does not read (PowerPC), so its instructions are not explained.
L2  Not explained: “mflr 0”
L3  Not explained: “stwu 1, -16(1)”
L4  Not explained: “stw 0, 20(1)”
L5  Not explained: “lwz 0, 20(1)”
L6  Not explained: “mtlr 0”
L7  Not explained: “addi 1, 1, 16”
L8  Not explained: “blr”
```

A file that is not text, or that is too large, gives a clear message.

## Whole projects

Open a folder and choose **Index project**. PlainSight reads the files one after another, and you can stop at any time. After that:

- **Flowchart** follows calls from one file into another. In `fixtures/project`, `main` in `main.cpp` calls `tooLoud` in `meter.cpp`.
- **Ask** can answer "Who calls tooLoud?" across files.
- **Classes** finds functions that are written in another file.
- **Report** covers the whole project.

For C++, PlainSight uses the language version, simple macros and include folders from `compile_commands.json`, if the project has one. It never runs the commands in it.

Hidden files, links and the usual build and package folders (`node_modules`, `build`, `dist`, `vendor` and similar) are left out.

## Ten languages

Choose the language under **Languages**. The window, the explanations and the reports change at once; the code stays as it is. This is one check and one action from [`fixtures/everyday.go`](../fixtures/everyday.go) in each language:

| Language | `if count <= 0 {` | `s.stock[name] += count` |
|---|---|---|
| English | If count is at most 0 | Add count to the entry at name in this object’s stock |
| German | Wenn count höchstens 0 ist | count zum Eintrag bei name in stock dieses Objekts addieren |
| Spanish | Si count es como máximo 0 | Sumar count a la entrada en name de stock de este objeto |
| Brazilian Portuguese | Se count é no máximo 0 | Somar count à entrada em name de stock deste objeto |
| French | Si count vaut au plus 0 | Ajouter count à l’entrée à name dans stock de cet objet |
| Italian | Se count è al massimo 0 | Aggiungere count alla voce a name in stock di questo oggetto |
| Polish | Jeśli count wynosi najwyżej 0 | Dodaj count do wpisu pod name w stock tego obiektu |
| Simplified Chinese | 如果 count 至多为 0 | 将 count 加到此对象的 stock 中位于 name 的条目 |
| Japanese | count が 0 以下の場合 | count をこのオブジェクトの stock の name の項目に加える |
| Russian | Если count не больше 0 | Прибавить count к записи по name в stock этого объекта |

![A Ruby function explained in German](images/in-german.png)

## Asking Claude or Codex

PlainSight needs no AI. If you have the Claude or Codex command-line program installed and are signed in, you can choose it in **Ask** or **Edit preview**.

1. PlainSight shows you the exact text it would send: your question and the lines of the one selected function.
2. Nothing is sent until you press **Send**.
3. Text that looks like a password or a key is refused. This check cannot find every secret, so read the text yourself.

The answer is marked as an interpretation to check against the code. Use and cost follow your own account with that service.

## The command line

| Command | What it does |
|---|---|
| `./plainsight` | Opens the built-in example |
| `./plainsight PATH` | Opens a file or a folder |
| `./plainsight --json PATH` | Prints the explanation as JSON and ends |
| `./plainsight --serve PATH` | Prints a private address to open in your own browser; Ctrl+C stops it |
| `./plainsight --version` | Prints the version |
| `./plainsight --help` | Prints the options |

`--json` is for other programs. Each function in `functions` has its name, its lines and its `rows`. One row looks like this:

```json
{"line": 16, "end": 16, "tag": "Check", "body": "If sample count is zero or negative", "depth": 0, "when": ""}
```

## Privacy and safety

- PlainSight runs on your computer. Reading, explaining, asking locally and reporting send nothing anywhere.
- The desktop app asks GitHub for the newest version about once a day. No files, names or results are sent, though GitHub sees your internet address. You can turn this off under **Updates** in the sidebar.
- The code you open is never run, built or installed.
- Your files are never written. **Edit preview** only offers a copy to download.
- The window talks only to PlainSight's own local server, which accepts requests only with a secret made new at each start.
- Only **Asking Claude or Codex** sends any of your code, and only after you press **Send**.

## Limits

- PlainSight explains what the code says, not what happened when it ran. Read the explanation together with the code.
- A file can be up to 3 MB, a network recording up to 1 GB. Reading stops after two minutes, or ten for a recording. A folder can list up to 15,000 files.
- Assembly is read for x86 and ARM. For other processors every instruction is marked Not explained.
- Scripts for zsh are read as Bash, so what only zsh knows can be misread.
- C++ that depends on missing headers or on unusual build settings is explained only in part, and PlainSight says so.
- The Flowchart shows what the code allows, not a recording of a run. Indirect calls can be missing.
- The translations have not been checked by native speakers.

## The desktop app

The desktop app contains everything it needs, including Python and the C++ parser. The finished apps are on the [releases page](https://github.com/Amishgangsta/Plain-Sight/releases/latest). To build them yourself, you need Node.js 24 and Python 3.12 or newer.

```sh
cd desktop
npm ci
npm run dist:linux  # AppImage, .zsync and .deb on Linux x86-64
npm run dist:win     # Windows installer; also works on Linux
npm run dist:mac     # on a Mac: Apple silicon and Intel
```

The results are in `desktop/release`. `prepare.py` downloads fixed versions of each part and checks them. The Windows and macOS apps are not signed, so those systems ask before the first start.

`node check.mjs PROGRAM`, run in `desktop`, opens a built app and goes through every language and every view.

### Preparing a release

The Linux build requires binutils, dpkg, squashfs-tools, zsync (including
`zsyncmake`) and FUSE 2 support to run the AppImage. Run the build from
`desktop` on Linux x86-64. It checks the embedded GitHub update address, the
desktop entry, the complete zsync block table and the Debian package.
Only after these checks succeed does it create `release/linux-<version>`.
Move any previous build of that version aside before rebuilding.

Run these checks from `desktop` before publishing.

```sh
python3 -m unittest test_linux_release
python3 linux_release.py verify
node check.mjs "$PWD"/release/linux-*/PlainSight-*-x86_64.AppImage
```

Use the AppImage path for the release being tested if several versions exist.
Install the DEB in a clean environment and launch PlainSight. Test an update
with AppImageUpdate and compare the updated file with the published SHA-256.
To verify packages built separately, put the three trusted Linux artifacts
in `release` and run `python3 linux_release.py stage`. Verification runs the
AppImage, so only use files from a trusted build.

Then make the small updates. Put the public packages an update should start from in
`cache/bases/<version>`, together with their `SHA256SUMS.txt`, and build the Windows
installer first.

```sh
python3 -m unittest test_updates
node --test test_updates.cjs
python3 make_updates.py linux
python3 make_updates.py windows
python3 make_updates.py sign
python3 make_updates.py verify
```

`sign` writes `update.json`, the list PlainSight reads when it looks for a new version. The
signing key is not in this repository. PlainSight accepts only a list signed with the key
that belongs to `updateKey` in `package.json`, so a fork needs its own key and address.

The release tag is `v` followed by the package version. Linux, Windows and Mac are always
released together. Upload the packages, the `.AppImage.zsync` file, both updates, `update.json`
and `SHA256SUMS.txt` before marking the release as latest: from that moment PlainSight
1.5.0 or newer finds the update the next time it checks. AppImages without an embedded update address need one
manual download. The size of an update varies by release.

## File Lens

PlainSight belongs to the File Lens family and opens the recordings File Lens makes. It does not need File Lens. `filelens.patch` adds a `plainsight` command to a File Lens source folder.

## Tests

```sh
.venv/bin/python -m unittest discover   # all readers, in Python
node test_i18n.mjs                      # every sentence in all ten languages
node test_links.mjs                     # the links from steps to lines
npm ci --ignore-scripts && node check.mjs   # the window, in Chrome
```

The tests never contact an AI service.

## How it is built

| Part | What it does |
|---|---|
| `app.py` | Starts PlainSight, its local server and its window |
| `index.html`, `ui.js`, `links.js` | The window |
| `filetypes.py` | The list of languages and their endings |
| `analyze.py`, `blocks.py`, `purpose.py` | Reads C++ and works out what a function is for |
| `analyze_js.mjs`, `analyze_json.py`, `analyze_har.py` | Read JavaScript, JSON and network recordings |
| `analyze_code.py`, `phrases.py`, `rules/` | Read all other languages, with rules for each in `rules/` |
| `i18n.js`, `grammar.js`, `messages_*.js` | The ten languages |
| `assistant_api.py` | Edit preview, and asking Claude or Codex |
| `demo/`, `fixtures/` | The example and the sample files |
| `bench/` | Test cases that measure the C++ reader |
| `desktop/` | The desktop app |
| `vendor/` | Parts made by others |
| `test_*.py`, `test_*.mjs`, `check.mjs` | The tests |

## Licence

Copyright (c) 2026 Randy Vickers.

PlainSight is open source. It is distributed under the [MIT License](../LICENSE), permitting use, modification, redistribution, and commercial application, subject to preservation of the original copyright and license notices.

Parts made by others keep their own licences. They are listed in [desktop/THIRD-PARTY.md](../desktop/THIRD-PARTY.md) and [vendor](../vendor).
