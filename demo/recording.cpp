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
#include <cstdio>

bool saveRecording(const char* fileName, const char* samples, int sampleCount) {
    if (sampleCount <= 0) {
        return false;
    }

    auto output = std::fopen(fileName, "wb");
    if (!output) {
        return false;
    }

    int written = std::fwrite(samples, 1, sampleCount, output);
    int closeStatus = std::fclose(output);
    return written == sampleCount && closeStatus == 0;
}

int main() {
    const char audio[] = { 10, 15, 17, 12 };
    if (!saveRecording("take.raw", audio, 4)) {
        std::puts("Recording could not be saved.");
        return 1;
    }
    std::puts("Recording saved.");
    return 0;
}
