// Paste into the display from the owner's own computer (owner, 2026-12-25: "right now I can't copy paste into a Wayland
// display and have to type everything myself"). linux/remote_view.sh serves noVNC's page with this module added.
//
// Ctrl+V (Cmd+V on a Mac, or Shift+Insert) on the display's picture types the owner's clipboard into the display, key by
// key, wherever its cursor is: Chrome's Google sign-in, the launcher, the game. Up to 2,000 characters a paste, English
// letters, digits, symbols and new lines (others came out jumbled, x11vnc changing the keyboard map for each: left out,
// with a note at the top of the view).
// Why typed, and not through the display's clipboard: x11vnc 0.9.16 on these Xwayland displays logs "Set CLIPBOARD" for
// what noVNC sends and then doesn't own it (tested 2026-12-25 on a throwaway display: nothing to paste there; a plain X
// program owns it fine), so noVNC's Clipboard panel and Ctrl+V in the display gave nothing. Key presses need nothing of it.
// Why the hidden text box: the view is plain http on the Tailscale address, where a browser won't let a page read the
// clipboard itself; a paste the owner makes into a text box of the page is always allowed. So for that one key press the
// focus moves to a hidden text box, the browser pastes into it, and its text is typed into the display. Works in the
// owner's Firefox 153 (2026-12-25: three pastes into :16's Google sign-in).
import UI from './app/ui.js';

const MAX = 2000;
const K = {ctrlL: 0xffe3, ctrlR: 0xffe4, shiftL: 0xffe1, shiftR: 0xffe2, altL: 0xffe9, superL: 0xffeb,
           ret: 0xff0d, tab: 0xff09};
const box = document.createElement('textarea');
box.tabIndex = -1;
box.setAttribute('aria-hidden', 'true');
box.style.cssText = 'position:fixed;left:-9999px;top:0;width:1px;height:1px;opacity:0';
document.body.appendChild(box);

let armed = null;                           // the paste key press being turned into a paste
let typing = Promise.resolve();             // pastes type one after another

const onPicture = el => UI.rfb && el instanceof HTMLCanvasElement &&
    document.getElementById('noVNC_container').contains(el);

window.addEventListener('keydown', e => {
    const v = e.code === 'KeyV' && (e.ctrlKey || e.metaKey) && !e.altKey;
    const ins = e.code === 'Insert' && e.shiftKey && !e.ctrlKey;
    if (!(v || ins) || !onPicture(e.target)) return;
    e.stopImmediatePropagation();   // not to noVNC: the browser's own paste (not prevented) goes to the box
    box.value = '';
    box.focus();
    const press = {};
    armed = press;
    setTimeout(() => { if (armed === press) { armed = null; UI.rfb && UI.rfb.focus(); } }, 1000);   // nothing pasted
}, true);

const keysym = ch => {
    const c = ch.codePointAt(0);
    if (ch === '\n') return K.ret;
    if (ch === '\t') return K.tab;
    if (ch === '\r') return -1;                              // (of \r\n)
    return c >= 0x20 && c < 0x7f ? c : 0;                   // ASCII: the keysym is the character
};

function type(text) {
    const rfb = UI.rfb;
    if (!rfb) return Promise.resolve();
    const all = Array.from(text), syms = all.slice(0, MAX).map(keysym).filter(k => k > 0);
    const out = all.map(keysym).filter(k => k === 0).length, cut = Math.max(0, all.length - MAX);
    if (out || cut) {
        UI.showStatus('Pasted as typing' + (out ? `; ${out} character(s) not on an English keyboard left out: type those` : '') +
                      (cut ? `; only the first ${MAX} characters` : ''), 'warn', 8000);
    }
    // The display must see no modifier while the text goes in (noVNC sent the owner's Ctrl, Shift or Cmd down: Cmd as
    // Alt on a Mac); x11vnc presses Shift itself where a character needs it.
    for (const k of [K.ctrlL, K.ctrlR, K.shiftL, K.shiftR, K.altL, K.superL]) rfb.sendKey(k, null, false);
    return new Promise(done => {
        let i = 0;
        const step = () => {
            const r = UI.rfb;
            if (r !== rfb) return done();                    // disconnected meanwhile
            for (const end = Math.min(i + 20, syms.length); i < end; i++) {
                r.sendKey(syms[i], null, true);
                r.sendKey(syms[i], null, false);
            }
            if (i < syms.length) return setTimeout(step, 30);
            done();   // (a modifier the owner still holds stays up in the display until pressed again: none left stuck)
        };
        step();
    });
}

// The second way, for a browser where Ctrl+V on the picture does nothing: noVNC's Clipboard panel (the left bar). Text
// pasted into its box is typed into the display the same way (click in the display's field first).
const panel = document.getElementById('noVNC_clipboard_text');
if (panel) {
    panel.addEventListener('paste', e => {
        const text = (e.clipboardData && e.clipboardData.getData('text/plain')) || '';
        if (text && UI.rfb) typing = typing.then(() => type(text));
    });
}

box.addEventListener('paste', e => {
    const press = armed;
    armed = null;
    e.preventDefault();
    if (!press || !UI.rfb) return;
    UI.rfb.focus();
    const text = (e.clipboardData && e.clipboardData.getData('text/plain')) || '';
    if (text) typing = typing.then(() => type(text));
});
