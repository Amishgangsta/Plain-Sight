<!--
============================================================
ORIGINAL SOFTWARE

Creator: Randy Vickers
Software Architect: Randy Vickers
Copyright (c) 2026 Randy Vickers

License: MIT for the contents of this repository. See LICENSE.
============================================================
-->
# PLAIN SIGHT

### See the code. Understand the logic. Follow the evidence. In your language.

**Breaking the barriers between programming languages and human languages.**

English · Deutsch · Español · Português (Brasil) · Français · Italiano · Polski · 简体中文 · 日本語 · Русский

[See the code](#see-beyond-the-code) · [Explore network recordings](#understand-network-communications) · [Choose a language](#speak-your-language) · [Use File Lens](#plainsight--file-lens) · [Check availability](#availability)

## Understanding software should not require speaking its language.

What makes a program stop? Which function decided that? What did the website actually receive from the server?

PlainSight helps you answer questions like these in everyday language. Read the explanation, select a step and follow it directly to the source.

**The evidence was always there. Now it is in PlainSight.**

## See Beyond the Code

PlainSight is a Linux desktop application for exploring C++, JavaScript, JSON and browser network recordings (HAR). It works independently or alongside [File Lens](https://github.com/Amishgangsta/File-Lens-Open-Anything).

In the recording example below, a single check determines whether the program even tries to save audio. Select **If sample count is zero or negative** and PlainSight highlights line 16. The next step shows what happens if the condition is true.

![PlainSight highlights the sample count check in the explanation and on line 16 of recording.cpp.](docs/images/source-linked-analysis.png)

*All screenshots show running applications with sample files. Open any image at full size to read the details. Wide comparisons show separate live windows on the same desktop.*

## Understand What Others Overlook

### Where did that explanation come from?

The **Purpose** panel tells you what supports an explanation.

| Label | How to read it |
|---|---|
| Source pattern | PlainSight recognized a sequence of operations in the code. |
| Source comment | The programmer described the intent. Check that the comment still matches the code. |
| Inferred from name | The name suggests a purpose. The implementation needs a closer look. |
| Unknown | The available evidence does not establish a clear purpose. |

The three windows below show why the distinction matters. PlainSight recognizes file operations in `saveRecording`. The name `encodeFrame` suggests a purpose. With the same calculation named `mix`, PlainSight leaves its purpose unknown.

![Three PlainSight windows show Source pattern, Inferred from name and Unknown for three sample functions.](docs/images/purpose-analysis.png)

### Follow the Logic

Index a C++ project to follow calls between functions and files. In this example, `main.cpp` passes a sound level of 95 to `tooLoud` in `meter.cpp`. The flowchart shows where the two possible answers lead.

![The project overview links main.cpp to tooLoud in meter.cpp and shows two return paths.](docs/images/project-intelligence.png)

The map shows possible relationships inferred from the source. A particular run may take only one path.

### Discover What Could Go Wrong

**Could a failed save erase the previous recording?** In this example, yes. Opening the file for writing on line 20 can erase the previous contents. The program tries to write the new audio on line 25. If that write fails, the old recording may already be gone.

![PlainSight highlights the file-opening operation on line 20 and explains the risk of replacing existing contents.](docs/images/failure-analysis.png)

**Read the logic before experiencing the failure.**

### Understand Network Communications

Open a HAR recording to inspect requests, responding servers, status codes and saved responses. PlainSight decodes Base64 text, formats JSON, identifies repeated answers and flags missing response bodies. It also lists web addresses embedded in responses.

Here, searching for `videoUrl` finds a matching response from `api.example.com`. The selected address on the left leads to the decoded JSON on line 44 on the right.

![A videoUrl filter finds a recorded request. PlainSight shows the 200 response, Base64 decoding and the matching JSON field.](docs/images/network-intelligence.png)

## Speak Your Language

Choose **Languages** in the lower-left corner. The interface, reports and requested AI replies each have their own setting. You can work in German, prepare a report in English and request an AI explanation in Japanese while keeping the same source file.

| Language | Native name |
|---|---|
| English | English |
| German | Deutsch |
| Spanish | Español |
| Brazilian Portuguese | Português (Brasil) |
| French | Français |
| Italian | Italiano |
| Polish | Polski |
| Simplified Chinese | 简体中文 |
| Japanese | 日本語 |
| Russian | Русский |

![The open interface menu lists all ten languages, with separate report and AI answer settings.](docs/images/language-selection.png)

The same recording example appears below in English and Spanish. Both windows highlight line 20. Some generated explanations fall back to English. Original code and recorded values stay unchanged.

![Two PlainSight windows explain the same line in English and Spanish.](docs/images/multilingual-analysis.png)

**One source. Ten languages. A broader understanding.**

## Built for More Than Programmers

| Who uses PlainSight | How it helps |
|---|---|
| Developers and maintainers | Follow unfamiliar C++ and JavaScript logic and explore C++ projects across files. |
| People working with AI-generated code | Check a suggested change against the source before accepting it. |
| Reverse engineers | Read supported source files recovered during an authorized investigation. |
| Security and forensic analysts | Compare source behavior with information captured in browser recordings. |
| Educators and students | Walk through decisions, conditions and early exits together. |
| Quality assurance teams | Identify possible failure paths to test. |
| Business owners | Review how a rule is implemented with the team building the software. |
| Website developers | Find API responses, status codes and embedded addresses. |
| International teams | Read explanations in different languages while referring to the same source lines. |
| Independent researchers | Explore supported files locally without an AI account. |

## Local Intelligence. Optional AI.

Once installed, PlainSight's local analysis works offline without an AI subscription or API key. **Ask** uses keyword matching and the source index for questions such as “Where does it start?”, “What calls this?” and “What can fail?”

The local result below identifies a caller of `saveRecording`. The menu also shows the optional Claude and Codex command-line providers. External requests can send your question and selected code to a provider. Review the prompt before confirming. No external request was made for this example.

![The offline caller lookup returns Program start at line 30. The provider menu shows Local, Claude CLI and Codex CLI.](docs/images/local-intelligence.png)

### Preview a change

The left window shows the original condition. The right window shows **Edit preview** with the removed and proposed lines. PlainSight checks whether the proposed source parses. You can download a separate copy without overwriting the original. A successful parse does not establish that a change works as intended.

![The original sample count check appears beside a second window showing the proposed change as a unified diff.](docs/images/edit-preview.png)

## PlainSight + File Lens

**File Lens reveals what is there. PlainSight helps you understand what it means.**

[File Lens — Open Anything](https://github.com/Amishgangsta/File-Lens-Open-Anything) investigates files, applications and websites. PlainSight is a separately installed companion that explains supported source files and captured network data.

| Start in File Lens | Continue in PlainSight |
|---|---|
| Inspect a supported source file | Follow an explanation to its source line. |
| Examine a website recording | Search decoded responses for what the server returned. |
| Find a JSON configuration | Read the settings alongside the original values. |
| Recover supported source artifacts | Explore the logic and possible failure paths before making changes. |

### From Discovery to Understanding

1. On Linux, open a supported file in File Lens with PlainSight installed.
2. Select **View in PlainSight**. The original file opens in a separate PlainSight window.
3. Select a step or setting to see the corresponding source. For a network recording, search the saved responses.

![File Lens 0.2.6 shows the View in PlainSight button beneath the settings.json file details.](docs/images/file-lens-integration.png)

Here the same `settings.json` file is open in both applications. File Lens shows the file details and contents. PlainSight explains each setting beside the original JSON.

![File Lens and PlainSight running side by side after opening the same settings.json file.](docs/images/combined-workflow.png)

### Website investigation

Capture website activity in File Lens and open the resulting `network.har` in PlainSight 1.2. Search for a phrase you saw on the page. If the recording contains it, inspect the matching response, server and status code.

### AI-assisted development

Open supported code generated by a coding assistant. Inspect the decisions and early exits, then trace an explanation back to the source before deciding whether to adopt the code.

### Software modernization

Use File Lens to identify supported source artifacts from a legacy system. In PlainSight, follow the relationships between functions and files before planning an authorized change.

## Supported Formats

| Format | Purpose |
|---|---|
| C++ | Source analysis, project indexing and logic interpretation |
| C++ headers | Definitions and relationships within projects |
| JavaScript | Script and application logic |
| JSON | Structured information and settings |
| HAR | Recorded browser requests and responses |

## Getting Started

**Standalone.** Open a supported file or folder. Select a step in **Side by side** to highlight its source. For a C++ folder, choose **Index project** and then **Flowchart**. Open **User manual** to group actions, decisions and early exits.

**With File Lens.** The applications install separately. Open a supported file and choose **View in PlainSight**. HAR support requires PlainSight 1.2 or later.

## Evidence Before Assumptions

PlainSight reads trusted source without executing the project. Static analysis cannot guarantee runtime behavior. HAR analysis is limited to what the browser recorded. Review recordings for sensitive information before sharing them.

## Availability

This page documents **PlainSight 1.2 for Linux** with ten languages. The screenshots show PlainSight 1.2 and File Lens 0.2.6. This public repository contains documentation and screenshots. It does not include the application source or installers.

## License

The [MIT License](LICENSE) covers the documentation and example screenshots distributed through this repository. The PlainSight application remains proprietary and is outside the scope of that license.

---

### Discover what was hidden in PlainSight.

**See the code. Understand the logic. Follow the evidence. In your language.**

Created and architected by **Randy Vickers**.

Copyright © 2026 Randy Vickers.
