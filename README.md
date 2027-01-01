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

<p align="center">
  <img src="docs/images/plainsight-icon.png" alt="PlainSight application icon" width="128">
</p>

<h1 align="center">PLAIN SIGHT</h1>

<h3 align="center">See the code. Understand the logic. Follow the evidence. In your language.</h3>

<p align="center">
  <strong>Breaking the barriers between programming languages and human languages.</strong>
</p>

<p align="center">
  English · Deutsch · Español · Português (Brasil) · Français · Italiano · Polski · 简体中文 · 日本語 · Русский
</p>

<p align="center">
  <a href="#open-source"><img alt="Open source, MIT License" src="https://img.shields.io/badge/open%20source-MIT%20License-2ea043?style=flat-square"></a>
  <img alt="Linux · Windows · macOS" src="https://img.shields.io/badge/Linux%20%C2%B7%20Windows%20%C2%B7%20macOS-desktop-2d81ff?style=flat-square">
  <img alt="35 file types" src="https://img.shields.io/badge/file%20types-35-f5a623?style=flat-square">
  <img alt="10 human languages" src="https://img.shields.io/badge/human%20languages-10-2d81ff?style=flat-square">
  <img alt="Analysis runs on your computer" src="https://img.shields.io/badge/analysis-on%20your%20computer-2ea043?style=flat-square">
  <a href="https://github.com/Amishgangsta/Plain-Sight/releases/latest"><img alt="Download" src="https://img.shields.io/badge/download-releases-2d81ff?style=flat-square"></a>
</p>

<p align="center">
  <strong>PlainSight is open source.</strong> The complete source code is in this repository, under the <a href="LICENSE">MIT License</a>.
</p>

<p align="center">
  <a href="#new-in-151">New in 1.5.1</a> · <a href="#download-and-install">Download and install</a> · <a href="#update-the-plainsight-you-have">Upgrade</a> · <a href="#plainsight--file-lens">File Lens</a> · <a href="GUIDE.md">Quick guide</a>
</p>

<h3 align="center">Understanding software should not require speaking its language.</h3>

<br>

<p align="center">
  <a href="docs/images/showcase/hero.png"><img src="docs/images/showcase/optimized/hero.png" alt="PlainSight 1.3 explains saveRecording step by step beside its C++ source, with line 16 highlighted in both." width="100%"></a>
  <br>
  <sub>Every step on the left leads to its line on the right. All pictures show the running applications with sample files. Select a picture to open it at full size.</sub>
</p>

## New in 1.5.1

- **Security enhancements.** The Linux AppImage keeps Chromium's sandbox enabled, even on machines that would otherwise switch it off. If the sandbox cannot start, use the Debian package on a supported system.
- **Startup improvements.** The browser version now opens the example instead of stalling at “Reading”, and the Windows reader no longer waits on the desktop app’s input at startup.
- **Updated runtime.** The desktop apps run on Electron 45.8.3.

For developers: the browser test harness uses `ws` 8.23.4. It is a development dependency, not part of the installed app.

**Already using PlainSight 1.5.0?** On Windows and Linux, you can [update from inside PlainSight](#future-updates-from-150-onward), using the signed update list introduced in 1.5.0, or use a [manual update](#update-the-plainsight-you-have). On a Mac with macOS 13+, replace the app by hand.

[Download PlainSight 1.5.1](#download-and-install) · [1.5.1 release notes](https://github.com/Amishgangsta/Plain-Sight/releases/tag/v1.5.1)

## New in 1.5.0

**Already using PlainSight 1.3.0 or 1.4.0?** [Update once by hand](#update-the-plainsight-you-have) to get future release notices inside PlainSight.

- **Smaller downloads.** The 1.5.0 Windows update was 449 KB compared with 126 MB for the full installer. The 1.5.0 Linux update was 1.2 MB and worked with both the AppImage and the Debian package. You choose when to install.
- **File Lens answers on every platform.** Windows and macOS join Linux in opening saved answers. Select **See proof** to trace a finding back to the evidence that supports it.
- **Open a project folder on Linux.** Right-click the folder and choose PlainSight from the full list of applications. Your default file manager stays the same. If you use an AppImage, add it to the application menu first with an AppImage manager. Thanks to [xmha97 for the suggestion](https://github.com/Amishgangsta/Plain-Sight/issues/2).
- **Cleaner installs.** Windows Setup removes the hidden installer copy left by 1.3.0 and keeps no new copy. On Linux, `./install.sh` can repair an interrupted setup and handle folder names with unusual characters.

[1.5.0 release notes](https://github.com/Amishgangsta/Plain-Sight/releases/tag/v1.5.0)

<table>
  <tr>
    <td width="25%" valign="top">
      <h3>📖 Everyday Words</h3>
      Source code, assembly, configuration files and browser network recordings, transformed into understandable, everyday language.
    </td>
    <td width="25%" valign="top">
      <h3>🔗 Linked to the Source</h3>
      Every explanation leads directly back to the evidence.<br><br><strong>Read it. Understand it. Verify it.</strong>
    </td>
    <td width="25%" valign="top">
      <h3>🌍 In Your Language</h3>
      Ten human languages across the interface and analysis experience.<br><br><strong>One source. Ten languages. A world of understanding.</strong>
    </td>
    <td width="25%" valign="top">
      <h3>🔒 Your Files Remain Yours</h3>
      Core analysis runs locally, without executing inspected software or overwriting original files.
    </td>
  </tr>
</table>

<br>

<table>
  <tr>
    <th align="center" width="25%">35</th>
    <th align="center" width="25%">10</th>
    <th align="center" width="25%">9</th>
    <th align="center" width="25%">1 GB</th>
  </tr>
  <tr>
    <td align="center">File types</td>
    <td align="center">Human languages</td>
    <td align="center">Interactive views</td>
    <td align="center">Largest network recording</td>
  </tr>
</table>

<p align="center"><strong>One powerful software comprehension platform.</strong></p>

---

## See Beyond the Code

PlainSight is an open-source, cross-platform software analysis and code comprehension application for **Windows, macOS and Linux**.

Supporting **35 file types, 10 human languages and nine interactive views**, PlainSight transforms complex source code, assembly, configuration files and browser network recordings into understandable, everyday language.

Explore program logic, trace function relationships, visualize execution paths and understand individual lines of code through explanations directly linked to their original source.

PlainSight performs its core analysis locally, without executing the inspected code, modifying original files or requiring artificial intelligence.

Use PlainSight independently or alongside [File Lens](https://github.com/Amishgangsta/File-Lens-Open-Anything) through its supported integration.

---

## Breaking the barriers between programming languages and human understanding.

Software should not be a mystery simply because you cannot read the language in which it was written.

PlainSight transforms complex source code, application logic, assembly instructions, configuration files and captured network communications into understandable, source-linked explanations.

---

## Software Intelligence Without AI Dependency

PlainSight incorporates its own local analysis engine, allowing users to investigate software without relying on artificial intelligence to interpret supported code.

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>No AI Required</h3>
      <ul>
        <li>No mandatory AI subscription</li>
        <li>No API key required for local analysis</li>
        <li>No account required</li>
        <li>Offline file analysis</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <h3>What You Can Rely On</h3>
      <ul>
        <li>No execution of inspected code</li>
        <li>No modification of original files</li>
        <li>Explicit identification of unexplained code</li>
      </ul>
    </td>
  </tr>
</table>

Optional Claude and Codex integration extends the experience when additional interpretation is desired.

---

## An Entirely Different Way to Understand Software

PlainSight provides nine specialized views within a unified interface.

| View | Capability |
|---|---|
| Side by Side | Interactive explanations linked directly to source code |
| Plain English | Step-by-step human-readable logic |
| User Manual | Function-level documentation and behavioral explanations |
| Source | Original, unmodified source code |
| Classes | Object structures, stored values and function relationships |
| Flowchart | Visual representation of decisions and function calls |
| Ask | Interactive local questions about software behavior |
| Edit Preview | Proposed changes, syntax validation and downloadable copies |
| Report | File-level and project-level analysis reports |

<p align="center">
  <a href="docs/images/showcase/nine-views.png"><img src="docs/images/showcase/optimized/nine-views.png" alt="Nine PlainSight windows show the same file in Plain English, User manual, Side by side, Source, Classes, Flowchart, Ask, Edit preview and Report." width="100%"></a>
  <br>
  <sub>One file in all nine views.</sub>
</p>

---

## From Individual Instructions to Entire Software Projects

Move beyond reading isolated lines of code.

- Investigate relationships between functions and files.
- Identify decisions, conditions, loops and return paths.
- Discover possible failure conditions.
- Explore class structures and data relationships.
- Trace supported function calls across indexed projects.
- Examine the evidence behind inferred software purpose.
- Generate reports for documentation and further investigation.

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/project-intelligence.png"><img src="docs/images/showcase/optimized/project-intelligence.png" alt="PlainSight links main in main.cpp to tooLoud in meter.cpp, answers what calls it, and shows an overview of 44 indexed files." width="100%"></a>
      <br>
      <sub>A call followed from main.cpp to meter.cpp and back, and an overview of a folder with 44 files.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/class-analysis.png"><img src="docs/images/showcase/optimized/class-analysis.png" alt="The Classes view lists stored values and methods for C++, Java, C# and SQL samples." width="100%"></a>
      <br>
      <sub>What each object stores and which functions use it, in C++, Java and C#, and what each table row stores in SQL.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/failure-analysis.png"><img src="docs/images/showcase/optimized/failure-analysis.png" alt="PlainSight highlights line 20 and explains that opening the file for writing can erase its previous contents before new data is saved." width="100%"></a>
      <br>
      <sub>A possible failure found in the source: line 20 can erase the old recording before the new one is saved.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/report.png"><img src="docs/images/showcase/optimized/report.png" alt="The Report view shows a project overview with buttons to save it as text or print it to PDF." width="100%"></a>
      <br>
      <sub>A report on a whole project, ready to save or print.</sub>
    </td>
  </tr>
</table>

---

## 35 Supported File Types and Languages

From modern application development to legacy software preservation, PlainSight brings an extensive range of technologies into a single comprehension environment.

| Category | Supported technologies |
|---|---|
| Systems programming | C, C++, Rust, Go |
| Application development | C#, Java, Kotlin, Swift, Objective-C, Dart |
| Web development | JavaScript, TypeScript, HTML, CSS, PHP |
| Scripting | Python, Ruby, Lua, Bash, PowerShell |
| Legacy software | COBOL, Visual Basic 6, Visual Basic .NET |
| Scientific computing | R, MATLAB |
| Low-level analysis | Assembly, Smali, WebAssembly, LLVM IR |
| Databases | SQL |
| Structured data | JSON, XML, YAML, TOML |
| Network investigation | HAR |

<p align="center">
  <a href="docs/images/showcase/programming-languages.png"><img src="docs/images/showcase/optimized/programming-languages.png" alt="Nine PlainSight windows explain Python, TypeScript, Java, Rust, Go, Swift, Kotlin, C# and PHP samples." width="100%"></a>
  <br>
  <sub>Python, TypeScript, Java, Rust, Go, Swift, Kotlin, C# and PHP.</sub>
</p>

### Understand Modern Software. Rediscover Legacy Software.

Explore technologies spanning decades of software development, from COBOL and Visual Basic 6 to Rust, Kotlin and WebAssembly.

PlainSight provides a common interface for understanding supported code regardless of its original programming language.

<p align="center">
  <a href="docs/images/showcase/legacy-analysis.png"><img src="docs/images/showcase/optimized/legacy-analysis.png" alt="PlainSight explains a COBOL paragraph in one window and a Visual Basic 6 routine in another." width="100%"></a>
  <br>
  <sub>COBOL and Visual Basic 6.</sub>
</p>

---

## Beyond Source Code

### Low-Level Software Analysis

Investigate supported representations of software closer to the machine.

<table>
  <tr>
    <td width="50%" valign="top">
      <ul>
        <li>x86 assembly</li>
        <li>ARM assembly</li>
        <li>Android Smali</li>
        <li>WebAssembly</li>
        <li>LLVM intermediate representation</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/android-analysis.png"><img src="docs/images/showcase/optimized/android-analysis.png" alt="PlainSight explains an Android Smali method, with line 112 highlighted in both panes." width="100%"></a>
      <br>
      <sub>Android Smali.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/assembly-analysis.png"><img src="docs/images/showcase/optimized/assembly-analysis.png" alt="PlainSight explains x86 assembly in one window and ARM assembly in another." width="100%"></a>
      <br>
      <sub>x86 assembly and ARM assembly.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/wasm-llvm.png"><img src="docs/images/showcase/optimized/wasm-llvm.png" alt="PlainSight explains WebAssembly text in one window and LLVM IR in another." width="100%"></a>
      <br>
      <sub>WebAssembly and LLVM IR.</sub>
    </td>
  </tr>
</table>

### Network Intelligence

Investigate captured browser communications and examine the information exchanged between websites and servers.

<table>
  <tr>
    <td width="50%" valign="top">
      <ul>
        <li>HTTP requests and responses</li>
        <li>Server addresses</li>
        <li>Response status codes</li>
        <li>Decoded Base64 text</li>
        <li>Structured JSON responses</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <ul>
        <li>Embedded web addresses</li>
        <li>Missing response bodies</li>
        <li>Searchable recorded response content</li>
        <li>HAR recordings up to 1 GB</li>
      </ul>
    </td>
  </tr>
</table>

<p align="center">
  <a href="docs/images/showcase/network-intelligence.png"><img src="docs/images/showcase/optimized/network-intelligence.png" alt="PlainSight summarizes a HAR recording and finds videoUrl in a decoded JSON response on line 44." width="100%"></a>
  <br>
  <sub>A summary of a recording, and a search for videoUrl that leads to the decoded response.</sub>
</p>

---

## Evidence Before Assumptions

PlainSight distinguishes between what the source establishes and what remains uncertain. How finely it does so depends on the language.

### C++: Five Evidence Classifications

In C++ source files and headers, PlainSight states a purpose for every function and class, and names the evidence behind it.

| Evidence classification | Meaning |
|---|---|
| Source Pattern | Recognized behavior within the implementation |
| Source Structure | Information established through code structure |
| Source Comment | Intent described by the original programmer |
| Inferred from Name | Possible purpose suggested by an identifier |
| Unknown | Insufficient evidence to establish purpose |

### All Other Languages: Simpler Labels

| Label | When it appears |
|---|---|
| Comment | The programmer wrote a comment for the function, class or section, and PlainSight shows those words |
| Name and Structure | A class, record or table without a comment is described from its name and contents (not in JavaScript) |
| No label | The steps are explained without a statement about their purpose |

Only C++ files are examined for a possible purpose suggested by a name, and only C++ files report a purpose as Unknown. Plain C uses the simpler labels.

### When Something Cannot Be Explained

Unsupported instructions are explicitly identified rather than silently presented as established facts. Most languages mark such a line “Not explained”. C++ and JavaScript mark it for review.

<p align="center">
  <a href="docs/images/showcase/evidence-classification.png"><img src="docs/images/showcase/optimized/evidence-classification.png" alt="Six PlainSight windows show the labels Source pattern, Source structure, Source comment, Inferred from name and Unknown, and PowerPC instructions marked Not explained." width="100%"></a>
  <br>
  <sub>The five labels in C++ samples, and assembly for an unsupported processor marked “Not explained”. Other languages use fewer labels.</sub>
</p>

---

## Your Software. Your Language.

Programming languages should not create human language barriers.

PlainSight supports ten human languages across its interface and analysis experience.

<p align="center">English · Deutsch · Español · Português (Brasil) · Français · Italiano · Polski · 简体中文 · 日本語 · Русский</p>

<p align="center"><strong>One source. Ten languages. A world of understanding.</strong></p>

<p align="center">
  <a href="docs/images/showcase/multilingual.png"><img src="docs/images/showcase/optimized/multilingual.png" alt="Six PlainSight windows explain line 20 of the same file in English, Spanish, French, Polish, Simplified Chinese and Russian." width="100%"></a>
  <br>
  <sub>The same line in English, Spanish, French, Polish, Simplified Chinese and Russian.</sub>
</p>

---

## Ask Your Software Questions

Investigate supported code using everyday questions.

- What does this function do?
- Where does the program start?
- What calls this function?
- What can fail?
- Which buttons are connected? (Qt connections in C++)
- What does this call?

Use the built-in local question system or optionally connect Claude or Codex for additional interpretation.

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/local-ask.png"><img src="docs/images/showcase/optimized/local-ask.png" alt="PlainSight answers questions with the provider set to Local, offline." width="100%"></a>
      <br>
      <sub>Answered on this computer, without external AI.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/showcase/ai-integration.png"><img src="docs/images/showcase/optimized/ai-integration.png" alt="The provider list offers Local, Claude CLI and Codex CLI, and the full prompt is shown before anything can be sent." width="100%"></a>
      <br>
      <sub>Choosing Claude or Codex. The full prompt is shown first. Nothing was sent for this picture.</sub>
    </td>
  </tr>
</table>

---

## Investigate Changes Before Applying Them

PlainSight's Edit Preview provides a controlled environment for examining proposed C++ and JavaScript changes.

<table>
  <tr>
    <td width="35%" valign="top">
      <ul>
        <li>Compare original and proposed code.</li>
        <li>Review the differences.</li>
        <li>Validate whether the proposed code parses.</li>
        <li>Download a separate modified copy.</li>
        <li>Preserve the original source.</li>
      </ul>
    </td>
    <td width="65%" valign="top">
      <a href="docs/images/showcase/edit-preview.png"><img src="docs/images/showcase/optimized/edit-preview.png" alt="Edit preview shows the original line removed and the proposed line added, with a button to download a proposed copy." width="100%"></a>
      <br>
      <sub>The original line and the proposed line. The original file is unchanged.</sub>
    </td>
  </tr>
</table>

---

## PlainSight + File Lens

### Follow a finding back to the evidence

On **Linux, Windows or macOS**, open a saved File Lens `.answers.json` file in PlainSight. The **Answers** page shows what File Lens found. Choose **See proof** under an answer to inspect its evidence. If matching recovered code or a network recording is available, you can open it from the same page.

### Open PlainSight directly from File Lens on Linux

[File Lens 0.3.4](https://github.com/Amishgangsta/File-Lens-Open-Anything/releases/tag/v0.3.4) offers two ways to continue an inspection in PlainSight.

| In File Lens | What opens in PlainSight |
|---|---|
| **Explain this** on a supported Windows or Linux program or a web recording | The Answers page with findings and supporting evidence |
| **View in PlainSight** on C++ source or headers, JavaScript, JSON or a HAR recording | The file itself, alongside its explanation |

File Lens detects the installed Debian package, a Linux source installation or an executable AppImage. Keep the AppImage’s original filename and place it in `~/Applications`, `~/AppImages` or `~/.local/bin`.

PlainSight also opens all 35 supported file types independently. [Read the quick guide](GUIDE.md#opening-file-lens-answers).

<p align="center">
  <a href="docs/images/showcase/file-lens-integration.png"><img src="docs/images/showcase/optimized/file-lens-integration.png" alt="File Lens 0.2.6 with its View in PlainSight button, and the PlainSight 1.3 window it opened with the same file." width="100%"></a>
  <br>
  <sub>Earlier versions shown here demonstrate “View in PlainSight” with the same file open in both applications.</sub>
</p>

---

## Built for More Than Programmers

<table>
  <tr>
    <td width="34%" valign="top">
      <ul>
        <li>Software developers</li>
        <li>Reverse engineers</li>
        <li>Digital forensic investigators</li>
        <li>Cybersecurity researchers</li>
      </ul>
    </td>
    <td width="33%" valign="top">
      <ul>
        <li>AI-assisted developers</li>
        <li>Software modernization specialists</li>
        <li>Quality assurance professionals</li>
        <li>Educators and students</li>
      </ul>
    </td>
    <td width="33%" valign="top">
      <ul>
        <li>Business owners</li>
        <li>International development teams</li>
        <li>Software preservation researchers</li>
      </ul>
    </td>
  </tr>
</table>

---

## Your Files Remain Yours

PlainSight performs its core analysis locally without executing inspected software or overwriting original files.

External AI requests require explicit confirmation and display the selected information before transmission.

While the desktop app is running, PlainSight checks GitHub for updates about once a day. GitHub sees your internet address. The check sends no inspected files, filenames or analysis results. To disable daily checks, open **Updates** at the bottom left and clear the checkbox. **Check now** still lets you check manually.

Static analysis describes supported source behavior and possible execution paths rather than guaranteeing actual runtime behavior.

---

## Download and Install

**First installation?** Choose the full version for your system. It includes Python and all parsers.

**Upgrading?** PlainSight 1.5.0 on Windows or Linux can use the [built-in updater](#future-updates-from-150-onward). The [manual update](#update-the-plainsight-you-have) covers 1.3.0 and 1.5.0 on Windows, and 1.3.0, 1.4.0 and 1.5.0 on Linux. For macOS or any other packaged version, use the full download.

> **Mac: PlainSight 1.5.1 needs macOS 13 or later.** On macOS 12 Monterey or earlier, do not replace your installed PlainSight. Keep the copy you have. Mac updates are a manual replacement, and the apps are not notarized.

| System | Full version | Upgrade to 1.5.1 |
|---|---|---|
| Linux x86-64 | [AppImage](https://github.com/Amishgangsta/Plain-Sight/releases/download/v1.5.1/PlainSight-1.5.1-x86_64.AppImage) or [Debian / Ubuntu](https://github.com/Amishgangsta/Plain-Sight/releases/download/v1.5.1/PlainSight-1.5.1-amd64.deb) | [Linux update](https://github.com/Amishgangsta/Plain-Sight/releases/download/v1.5.1/PlainSight-1.5.1-Update-Linux.run), from 1.3.0, 1.4.0 or 1.5.0 |
| Windows x64 | [Setup EXE](https://github.com/Amishgangsta/Plain-Sight/releases/download/v1.5.1/PlainSight-Setup-1.5.1.exe) | [Windows update](https://github.com/Amishgangsta/Plain-Sight/releases/download/v1.5.1/PlainSight-1.5.1-Update-Windows.exe), from 1.3.0 or 1.5.0 |
| **macOS 13+ (Electron 45.8.3)** | [Apple silicon ZIP](https://github.com/Amishgangsta/Plain-Sight/releases/download/v1.5.1/PlainSight-1.5.1-mac-arm64.zip) | Replace by hand with the full version |
| **macOS 13+ (Electron 45.8.3)** | [Intel ZIP](https://github.com/Amishgangsta/Plain-Sight/releases/download/v1.5.1/PlainSight-1.5.1-mac-x64.zip) | Replace by hand with the full version |

The [checksums](https://github.com/Amishgangsta/Plain-Sight/releases/download/v1.5.1/SHA256SUMS.txt) cover every file. On Linux, run `sha256sum --ignore-missing -c SHA256SUMS.txt` and confirm your filename shows OK before continuing.

### Install the full version

- AppImage — run `chmod +x PlainSight-1.5.1-x86_64.AppImage`, then `./PlainSight-1.5.1-x86_64.AppImage`. FUSE 2 support is required. If its sandbox cannot start, use the Debian package on a supported system.
- Debian or Ubuntu — run `sudo apt install ./PlainSight-1.5.1-amd64.deb`.
- Windows — run the Setup EXE. The app is not signed, so Windows shows a warning. Choose **More info**, then **Run anyway**.
- Mac (macOS 13+) — unpack the ZIP and move PlainSight to Applications. The app is not signed or notarized, so macOS stops it the first time. Open **System Settings → Privacy & Security** and choose **Open Anyway**. If macOS says the app is damaged, run `xattr -dr com.apple.quarantine /Applications/PlainSight.app` in Terminal.

### Update the PlainSight you have

Close PlainSight before running a manual update. Your files and settings stay in place.

- **Windows (PlainSight 1.3.0 or 1.5.0)** — Run `PlainSight-1.5.1-Update-Windows.exe`. Windows may ask for permission.
- **Linux (PlainSight 1.3.0, 1.4.0 or 1.5.0)** — In the download folder, run `sh PlainSight-1.5.1-Update-Linux.run`. Alternatively, open the file’s **Properties**, allow it to run as a program, then open it. The updater looks for the Debian package and AppImages in common locations. Confirm the copy you want to update. Debian may ask for your password.
- **macOS 13+** — Unpack the ZIP for your processor, drag PlainSight into **Applications** and choose **Replace**.
- **Linux source checkout** — Run `git pull --ff-only` in the PlainSight repository, then run `./install.sh`.

If the updater cannot verify the required files in your existing installation, use the full version for your system.

### Future updates from 1.5.0 onward

Open **Updates → Check now** or wait for the daily check. When a new release appears, **Later** hides the notice for that version for 24 hours.

- **Linux and Windows** — When an in-app update is available for your installation, choose **Update now**. PlainSight checks the signed update list, verifies the download, closes and reopens on the file you were viewing. If your copy needs a full download, choose **Get the full version**.
- **macOS 13+** — Choose **How to update** for instructions on replacing the app with the new ZIP download.

---

## Desktop Platform Support

| Platform | Build format |
|---|---|
| Linux | AppImage, DEB |
| Windows | Installer |
| macOS | Apple Silicon and Intel builds, macOS 13+ |

PlainSight reads `update.json` during its update check. External AppImage update tools use the companion `.zsync` file. You can skip both when downloading manually. See the [release instructions](docs/MANUAL.md#preparing-a-release) for packaging details.

---

## Open Source

**PlainSight is open source under the [MIT License](LICENSE).** This repository contains the complete source code of PlainSight 1.5.1, including the application, the readers for all 35 file types, the ten languages, the desktop build system and the tests. The installers are made from it.

You may read it, use it, change it, share it and sell it, as long as you keep the copyright and license notices.

### Run from Source

These steps are for Linux. You need Python 3.11 or newer with `python3-venv`, `g++`, Chrome or Chromium, and Zenity. Reading JavaScript also needs Node.js 16 or newer.

```sh
git clone https://github.com/Amishgangsta/Plain-Sight.git
cd Plain-Sight
./install.sh --no-menu
./plainsight
```

### Find Your Way Around

| To learn about | Read |
|---|---|
| Using PlainSight, in two minutes | [Quick guide](GUIDE.md) |
| Every view, every language and the command line | [Manual](docs/MANUAL.md) |
| Building the Linux, Windows and macOS apps | [The desktop app](docs/MANUAL.md#the-desktop-app) |
| Running the tests | [Tests](docs/MANUAL.md#tests) |
| What each part of the code does | [How it is built](docs/MANUAL.md#how-it-is-built) |

**Which explanation left you guessing?** [Tell me in Discussions](https://github.com/Amishgangsta/Plain-Sight/discussions). Include the file type, the view you used and what you expected to learn. For a bug, [open an issue](https://github.com/Amishgangsta/Plain-Sight/issues) with your operating system and PlainSight version. Please use a made-up example and keep private code and recordings out of public posts.

---

<h2 align="center">Discover What Was Hidden in PlainSight.</h2>

<p align="center"><strong>See the code. Understand the logic. Follow the evidence. In your language.</strong></p>

<p align="center">Created and architected by <strong>Randy Vickers</strong>.</p>

## License

Copyright © 2026 Randy Vickers.

PlainSight is open source. It is distributed under the [MIT License](LICENSE), permitting use, modification, redistribution, and commercial application, subject to preservation of the original copyright and license notices.

Parts made by others keep their own licenses. They are listed in [desktop/THIRD-PARTY.md](desktop/THIRD-PARTY.md) and [vendor](vendor).
