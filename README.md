<!--
============================================================
ORIGINAL SOFTWARE

Creator: Randy Vickers
Software Architect: Randy Vickers
Copyright (c) 2026 Randy Vickers

License: MIT for the contents of this repository. See LICENSE.
============================================================
-->
# Plain-Sight

**Read what a program does in everyday language. Select a step to see the code behind it.**

PlainSight is a Linux desktop reader for C++, JavaScript, JSON and browser network recordings (HAR). It works offline, with no AI account required for local analysis.

## Could saving a new recording erase the old one even if the save fails?

Yes, in the example below. PlainSight highlights **line 20**, where opening the file for writing can erase its previous contents. The program attempts to write the new recording on **line 25**. By the time that write fails, the old recording may already be gone.

![PlainSight displays the recording example side by side, with the explanation and corresponding C++ line 20 highlighted.](docs/recording.png)

## What makes PlainSight different

- **Check the explanation yourself.** Select an action, decision or early exit to highlight the corresponding source. The Purpose panel distinguishes patterns in the code, programmer comments, guesses based on names and cases where the purpose is unknown.
- **Follow a decision across files.** Index a C++ project, open the flowchart and follow a call into another file. Ask “Who calls this?” or “What can fail?” locally. The map shows possible relationships inferred from source. A particular run can take a different path.
- **Read what the browser received.** Open a HAR file to inspect requests and responses. PlainSight decodes Base64 text, formats JSON, identifies repeated answers and lets you search the decoded text. It also lists web addresses buried inside responses.
- **Keep the original in view.** Switch between the source, step-by-step explanations and a user manual. Edit preview shows a proposed change separately and leaves the original file untouched.

## How it works with File Lens

**[File Lens](https://github.com/Amishgangsta/File-Lens-Open-Anything) gathers the raw data. PlainSight helps you understand it.**

On Linux, with both applications installed, open a supported file in File Lens and select **View in PlainSight**. File Lens opens the original file in a separate PlainSight window. You can also open files directly in PlainSight without File Lens.

For example, to find out what a website returned after a search, open the `network.har` recording from File Lens in PlainSight 1.2. Type a word from the results into the filter. Open a matching entry to see which server answered, the response status and the text the browser saved. If the recording omitted the response body, PlainSight tells you it is missing.

PlainSight is a separate installation. File Lens does not bundle it.

## Ten languages

Choose **Languages** in the lower-left corner to set the interface, report and requested AI reply languages independently.

English · Deutsch · Español · Português (Brasil) · Français · Italiano · Polski · 简体中文 · 日本語 · Русский

Some generated explanations fall back to English. Source code and recorded values stay in their original form.

## Local by default

PlainSight reads trusted source without running the project. Local questions use the source index and keyword matching. Optional Claude and Codex requests can send selected code and your question to the provider after you review and confirm the request. HAR files can contain private information. Review recordings before sharing them.

## Availability

This repository introduces PlainSight 1.2 for Linux. It contains documentation and an example screenshot. Application source and installers are not included.

## License

The [MIT License](LICENSE) covers this repository’s README and example screenshot. The PlainSight application remains proprietary and is outside the scope of this license.

Copyright © 2026 Randy Vickers.
