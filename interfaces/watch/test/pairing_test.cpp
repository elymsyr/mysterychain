// PC check for pairing.h: who gets the link, and what the button does while the keychain asks.
//   g++ -std=c++17 -I../firmware pairing_test.cpp -o /tmp/pairing_test && /tmp/pairing_test
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include "pairing.h"
using namespace pairing;

// The sketch's side: takes the line for the phone and the two requests
static std::string said() { std::string s = say ? say : ""; say = nullptr; return s; }
static bool took(bool &flag) { bool f = flag; flag = false; return f; }
static void reset() { open = false, st = NONE, say = nullptr, encrypt = forget = drop = false; }
// A phone connects and introduces itself; key: both sides still have the key of an earlier pairing
static void phone(const char *arg, bool key, bool owned, uint32_t now) { connected(now), hello(arg, key, owned, now); }

int main() {
  // The owner's phone: encrypted first, then welcome
  reset(), phone("1 Mine", true, true, 0);
  assert(said() == "" && took(encrypt) && !linked());
  tick(100, false);
  assert(!linked());
  tick(200, true);
  assert(linked() && said() == "welcome\n" && !took(forget));
  hello("1 Mine", true, true, 300);  // the reply got lost, it asks again
  assert(linked() && said() == "welcome\n");
  disconnected();
  assert(!linked());

  // A stranger while another phone owns it: told so, then dropped
  reset(), phone("0 Other", false, true, 0);
  assert(said() == "denied\n" && !asking());
  tick(DROP_MS - 1, false);
  assert(!took(drop));
  tick(DROP_MS, false);
  assert(took(drop));
  // ... also when it only claims to have the key, or the keychain has one the phone has lost
  reset(), phone("1 Other", false, true, 0);
  assert(said() == "denied\n");
  reset(), phone("0 Mine", true, true, 0);
  assert(said() == "denied\n");
  // ... encryption alone never lets it in
  tick(100, true);
  assert(!linked());

  // Pairing mode: a new phone asks, two taps accept, the old owner is forgotten
  reset(), start(1000);
  assert(open && showing());
  phone("0 New phone", false, true, 5000);
  assert(asking() && said() == "ask\n" && !strcmp(name, "New phone"));
  tick(6000, true);  // encrypted on its own: still only asking
  assert(asking() && !linked());
  assert(tap(2, 7000));
  assert(accepted() && said() == "accepted\n" && took(forget) && !linked());
  hello("1 New phone", false, false, 7500);  // its key isn't saved here yet
  assert(accepted() && said() == "");
  tick(8000, true);
  assert(linked() && !open && !showing() && said() == "welcome\n");
  assert(!tap(1, 9000));  // the button is the pet's again

  // One tap refuses; pairing mode stays for the right phone, one more tap closes it
  reset(), start(0), phone("0 New", false, true, 100), said();
  assert(tap(1, 200));
  assert(said() == "refused\n" && !asking() && open && !took(forget));
  assert(tap(1, 5000) && !open && !tap(1, 6000));
  // No answer: refused
  reset(), start(0), phone("0 New", false, true, 100), said();
  tick(100 + ASK_MS, false);
  assert(said() == "refused\n" && !asking());
  // The loop's clock is read before the event's: a tick a little in the past is no timeout
  reset(), start(105), tick(100, false);
  assert(open);
  phone("0 New", false, true, 110), tick(108, false);
  assert(asking() && said() == "ask\n");
  // Accepted, but the phone never finished: refused, not linked
  reset(), start(0), phone("0 New", false, true, 100), tap(2, 200), said();
  tick(200 + SECURE_MS, false);
  assert(said() == "refused\n" && !linked());

  // The old owner is turned away while pairing mode is on, also if it was connected already
  reset(), start(0), phone("1 Mine", true, true, 100);
  assert(said() == "busy\n" && !asking() && !took(encrypt));
  reset(), phone("1 Mine", true, true, 0), tick(100, true), said();
  start(200);
  assert(!linked() && said() == "busy\n");

  // Pairing mode ends by itself, but not in the middle of a question
  reset(), start(0);
  tick(OPEN_MS - 1, false);
  assert(open);
  tick(OPEN_MS, false);
  assert(!open);
  reset(), start(0), phone("0 New", false, true, OPEN_MS - 1000);
  tick(OPEN_MS + 1000, false);
  assert(open && asking());

  // Nobody owns it: a phone may ask without pairing mode
  reset(), phone("0 First", false, false, 0);
  assert(asking() && said() == "ask\n");

  // An older app (no #hello) and a silent one are dropped
  reset(), connected(0), stranger(500);
  assert(said() == "denied\n" && !linked());
  tick(500 + DROP_MS, false);
  assert(took(drop));
  reset(), connected(0);
  tick(HELLO_MS - 1, false);
  assert(!took(drop));
  tick(HELLO_MS, false), tick(HELLO_MS + DROP_MS, false);
  assert(took(drop));
  // The owner's phone that can't encrypt is dropped without "denied": it tries again
  reset(), phone("1 Mine", true, true, 0), tick(SECURE_MS, false);
  assert(said() == "" && !linked());

  // A name is cut to the buffer, none at all still asks
  reset(), phone("0 abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz", false, false, 0);
  assert(strlen(name) == sizeof name - 1);
  reset(), phone("0", false, false, 0);
  assert(asking() && name[0]);

  // Only an accepted phone may pair at the Bluetooth level
  reset(), start(0), phone("0 New", false, true, 100);
  assert(!accepted());
  tap(2, 200);
  assert(accepted());
  disconnected();
  assert(!accepted());
  puts("ok");
}
