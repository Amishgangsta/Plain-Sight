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
# PlainSight 1.4 quick guide

PlainSight reads code and tells you, step by step in everyday language, what it does. The original
code stays beside the explanation, and every sentence links back to the line it came from.

## What it reads

Thirty-five kinds of file: C++, C, C#, Java, JavaScript, TypeScript, Python, Go, Rust, Kotlin, Swift, Objective-C, Dart, PHP, Ruby, Lua, R,
MATLAB, Visual Basic .NET, Visual Basic 6, COBOL, Bash, PowerShell, SQL, HTML, CSS, XML, YAML, TOML, JSON, HAR,
Assembly, Smali, WebAssembly and LLVM IR.

The explanations come in ten languages. A line PlainSight does not understand is marked **Not explained**; it does not
guess. The **why** in the Purpose box is worked out for C++ only; for the
other languages it shows the programmer's own comment where there is one.

## Open it

- Click the **PlainSight** icon (taskbar on Linux, Start menu on Windows, Applications on a Mac). It opens a small recording example to show how it works.
- Choose **Open file** or **Open folder** to read your own code. Nothing is changed or run.
- A **HAR file** (a browser network recording, such as File Lens's `network.har`) opens with one section per
  request. Scrambled (base64) answers are decoded, so you can read them. Type any text in the filter box, such as part
  of a web address, to find the entries whose answers contain it.

### Opening File Lens answers

Open a `.answers.json` file from File Lens to start on the **Answers** page.
Select **See proof** under an answer to check the evidence. When matching recovered
code or a matching recording is available, you can open it from the same page.

## The buttons along the top

| Button | What it shows |
|---|---|
| Side by side | Plain English on the left, the code on the right. Click a step to light up its line. |
| Plain English | Only the explanation, step by step. |
| User manual | The function's purpose first, then its actions, decisions and early exits grouped together. |
| Source | Only the original code. |
| Classes | Each data type, its fields, and which functions use them. |
| Flowchart | How functions call each other. Use **Index project** first for a whole folder. |
| Ask | Questions such as "What can fail?" or "Who calls this?", answered offline. |
| Edit preview | Try a text change and see the difference. Your file is never written. |
| Report | A printable summary of a file or the whole project. |

## Reading the Purpose box

Each function has a **Purpose** with a label saying where the explanation came from:

- **Source pattern**: worked out from what the code does, such as counting, adding up, finding, checking or
  keeping a value within limits.
- **Source comment**: taken from the programmer's own comment. Comments can be out of date.
- **Inferred from name**: only a guess from the function's name. Treat it as a hint.
- **Unknown**: PlainSight could not explain it reliably, so it says nothing rather than guess.

For an **Unknown** function, the button **Ask Claude or Codex what it is for** fills in the question for you.
Nothing is sent until you have read the exact text and pressed **Send**. This sends only that one function to
the service you chose, using your own sign-in. The answer is labelled as an interpretation to check against
the code.

## What it is good at, and its limits

- It never ran the code, so it explains what the code says, not what happened when it ran.
- Wrong explanations were the main thing tested for. Across 77 test functions, many of them built as traps, it
  gave none.
- Common jobs get a full plain sentence: counting, totals, smallest and largest, "is there any", "are they
  all", searches, lookups, limits and bands such as grades or prices.
- Unusual code gets the step-by-step list instead of a summary. The steps are still linked to their lines.

## Update or reinstall

Starting with the 1.4.0 Linux AppImage, compatible external update tools can
check GitHub for new releases and reuse unchanged parts of your download.
If your older AppImage has no update information, download the new AppImage
manually once. PlainSight itself does not check for updates.

You can still install the newer desktop package manually. If you run PlainSight from its folder on Linux, run `./install.sh` in the PlainSight folder after `git pull`. It sets up its tools, adds the menu entry and pins
the taskbar icon.
