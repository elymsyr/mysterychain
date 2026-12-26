// Who may use the link. The keychain has one owner phone: the one whose Bluetooth key (bond) it keeps. A phone says
// "#hello <0|1> <name>" (1 = it has the key) before anything else; until it's welcome the sketch takes no other line
// from it and tells it nothing. Holding the button at power-on opens pairing mode: a new phone's name shows on the
// screen, two taps accept it (the old owner's key is deleted), one tap refuses. Logic only, no Arduino: the sketch
// feeds it events and acts on `say`, `encrypt`, `forget` and `drop`. PC check: test/pairing_test.cpp.
#pragma once
#include <cstdint>
#include <cstring>

namespace pairing {

const int32_t OPEN_MS = 120000;   // pairing mode ends by itself after this long
const int32_t ASK_MS = 30000;     // no answer on the button by then: refused
const int32_t SECURE_MS = 45000;  // the phone's side of pairing (Android may ask there too), or the owner's encryption
const int32_t HELLO_MS = 10000;   // a phone that hasn't introduced itself by then is dropped
const int32_t DROP_MS = 300;      // the last line gets this long to reach the phone

enum State : uint8_t { NONE, HELLO, ASK, SECURE, OWNER, DROP };
volatile State st = NONE;  // read by the radio task too, see accepted()
bool open;                 // pairing mode
bool fresh;                // SECURE: a phone just accepted (else the owner coming back)
char name[25];             // the phone that asks
uint32_t openT, t;         // pairing mode / the state began
const char *say;           // a line for the phone
bool encrypt, forget, drop;  // for the sketch: start encryption / delete the owner's key / disconnect

inline bool linked() { return st == OWNER; }
inline bool asking() { return st == ASK; }
inline bool accepted() { return st == SECURE && fresh; }  // the only time a phone may pair at the Bluetooth level
inline bool showing() { return open || asking() || accepted(); }  // the screen and the button belong to pairing

inline void to(State s, uint32_t now) { st = s, t = now; }
inline void turnAway(const char *why, uint32_t now) { say = why, to(DROP, now); }

inline void start(uint32_t now) {  // pairing mode on
  open = true, openT = now;
  if (st != NONE) turnAway("busy\n", now);  // the old owner was quicker than the hold
}

inline void connected(uint32_t now) { say = nullptr, to(HELLO, now); }
inline void disconnected() { st = NONE; }

// arg: what follows "#hello "; key: the keychain has a key for this phone; owned: it has one for any phone
inline void hello(const char *arg, bool key, bool owned, uint32_t now) {
  if (st == OWNER) say = "welcome\n";  // it missed the answer
  else if (st == ASK) say = "ask\n";
  if (st != HELLO) return;
  if (key && arg[0] == '1') {
    if (open) turnAway("busy\n", now);  // it reconnects by itself: must not take the link from the new phone
    else encrypt = true, fresh = false, to(SECURE, now);
  } else if (open || !owned) {
    strncpy(name, arg[0] && arg[1] && arg[2] ? arg + 2 : "a phone", sizeof name - 1);
    say = "ask\n", to(ASK, now);
  } else turnAway("denied\n", now);
}

inline void stranger(uint32_t now) {  // any other line before it's welcome: an app from before pairing
  if (st == HELLO) turnAway("denied\n", now);
}

inline bool tap(int n, uint32_t now) {  // a run of n button taps; false: not for pairing
  if (st == ASK) {
    if (n >= 2) fresh = forget = true, say = "accepted\n", to(SECURE, now);
    else turnAway("refused\n", now);
    return true;
  }
  if (accepted()) return true;  // waiting for the phone
  bool was = open;
  open = false;
  return was;
}

inline void tick(uint32_t now, bool secured) {  // secured: encrypted with a key the keychain has saved
  int32_t e = now - t;  // signed: `now` may be a little older than the state
  if (st == HELLO && e >= HELLO_MS) to(DROP, now);
  else if (st == ASK && e >= ASK_MS) turnAway("refused\n", now);
  else if (st == SECURE && secured) {
    if (fresh) open = false;
    say = "welcome\n", to(OWNER, now);
  } else if (st == SECURE && e >= SECURE_MS) turnAway(fresh ? "refused\n" : nullptr, now);  // the owner tries again
  else if (st == DROP && e >= DROP_MS) drop = true, t = now;
  if (open && !asking() && !accepted() && int32_t(now - openT) >= OPEN_MS) open = false;
}

}  // namespace pairing
