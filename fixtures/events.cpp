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
struct Button { void clicked(); };
struct Window {
    void onSave() {}
    void wire(Button* save);
};
void connect(Button*, void (Button::*)(), Window*, void (Window::*)());
void Window::wire(Button* save) {
    connect(save, &Button::clicked, this, &Window::onSave);
}
