// What the meter knows, and the decisions that follow from that alone: which screen to
// show, how bright, what the LED does and what a button press was. Nothing here touches
// the hardware.
#pragma once

#include <stdint.h>

#include "oracle.h"
#include "tower.h"

constexpr int MAX_PROVIDERS = 2;
constexpr int MAX_WINDOWS = 2;
constexpr int MAX_JOBS = 5;  // MAX_ROWS in host/agents.py
constexpr int WEEK_DAYS = 7;

// One rate-limit window, e.g. Claude's 5-hour session or a weekly limit.
struct Window {
  char label[10];
  float used;         // percent of the limit consumed, 0..100
  uint32_t resetsAt;  // Unix seconds; 0 when unknown
  uint32_t durMin;    // window length in minutes; 0 when unknown
  uint32_t outAt;     // Unix seconds when it will run out at this pace; 0 if it will last
};

// One account. Two share the usage screen; a single one has it to itself.
struct Provider {
  bool present;
  char name[12];
  char plan[14];
  char status[40];     // shown instead of meters when there are no windows; '\n' splits lines
  uint32_t color;      // accent, 0xRRGGBB
  uint32_t fetchedAt;  // Unix seconds when the Mac last got fresh numbers; 0 when never
  uint8_t running;     // how many of this account's agents are working right now
  uint8_t ready;       // how many have finished and are ready for another prompt
  uint8_t nWin;
  Window win[MAX_WINDOWS];
};

// An agent that has stopped and is waiting for the user. Takes over the whole screen.
struct Ask {
  bool active;
  uint8_t prov;      // index into Model::prov
  char project[28];  // folder the agent is working in
  char why[20];      // e.g. "needs approval"
  uint32_t since;    // Unix seconds when it started waiting
  uint8_t more;      // how many other agents are also waiting
  char app[16];      // the app a button press opens; empty when unknown
};

// One line of the running screen: the agents of one account that are in the same project
// and either all running or all finished.
struct Job {
  uint8_t prov;  // index into Model::prov
  bool ready;    // finished, and ready for another prompt
  uint8_t count;
  char project[28];
  uint32_t since;  // Unix seconds when the longest-running one started; 0 when unknown
};

// The companion. The Mac keeps its name and level; see host/companion.py.
struct Buddy {
  bool shown;
  char name[12];
  uint8_t level;
  uint8_t progress;  // percent of the way to the next level
  uint8_t hat;       // see Hat in buddy.h
  uint8_t unlocked;  // the hat that came with this level, if any
  uint8_t coat;
};

struct Badges {
  uint16_t earned = 0;  // one bit for each, see badges.h
  int8_t news = -1;     // one that has yet to be shown, if any
  int8_t coat = -1;     // the coat that comes with that, if any
};

struct Today {
  uint16_t finished;  // runs completed
  uint16_t worked;    // minutes of work, added up over all agents
  uint16_t waited;    // minutes during which some agent was waiting for the user
  uint16_t longest;   // minutes taken by the longest completed run
  uint16_t week[WEEK_DAYS];  // runs completed on each of the last days, today last
  uint16_t streak;    // days in a row with any
};

enum class Page : uint8_t { Home, Usage, Today, Badges, Tower, Oracle };

// Times ending in "Until" are on the clock of Model::ms, and 0 when not in effect.
struct Model {
  Provider prov[MAX_PROVIDERS];
  Ask ask;
  uint8_t nJobs;
  Job jobs[MAX_JOBS];
  uint8_t moreJobs;  // agents that did not fit in `jobs`
  Buddy buddy;
  ::Badges badges;
  Today today;
  ::Tower tower;
  ::Oracle oracle;
  uint32_t finished;  // runs ever

  bool everSynced;      // the Mac has sent at least one update since boot
  bool linkUp;          // the Mac is still sending updates
  uint32_t quietSince;  // when the link was lost, or the board started, on the clock of `ms`
  bool away;            // nobody has touched the Mac for a while...
  bool longGone;        // ...or even for hours, so there is no one to notice anything
  uint32_t now;         // Unix seconds, as last told by the Mac plus local uptime
  int32_t utcOffset;    // seconds
  bool clock24;
  uint32_t ms;          // free-running milliseconds

  bool ship;   // the screen shows the inside of a rocket (upright, with the companion on board)
  bool cased;  // the meter is in the case in case/, so the LED shines through plastic

  Page page;                // what the button last asked to see...
  uint32_t pageUntil;       // ...and until when
  uint32_t awakeUntil;      // the button was pressed, so keep the screen bright
  uint32_t cheerUntil;      // an agent has just finished
  uint32_t greetUntil;      // someone has just come back to the Mac
  uint32_t doneUntil;       // the last running agent has just finished
  uint32_t flightMs;        // when the first agent started, or the last one stopped
  uint8_t stop;             // on the rocket's route, see stopFor...
  uint32_t stopMs;          // ...and when it set off for there from the one before
  uint32_t levelUpUntil;
  uint32_t badgeUntil;      // badges.news is being shown
  char party[32];           // what the Mac has fireworks for...
  uint32_t partyUntil;      // ...and until when
  char toast[24];           // short message over the bottom of the screen
  uint32_t toastUntil;
};

constexpr uint32_t PAGE_MS = 12000;
constexpr uint32_t BADGE_TURN_MS = 2500;  // for each on the page with all of them
constexpr uint32_t CHEER_MS = 4000;
constexpr uint32_t GREET_MS = 6000;
constexpr uint32_t DONE_MS = 5000;
constexpr uint32_t LIFT_MS = 3200;  // from the pad into space, or back
constexpr uint32_t JUMP_MS = 2400;  // from one planet to the next...
constexpr uint32_t HELLO_MS = 6000;  // ...of which this much later nothing is said any more
constexpr uint32_t PATIENCE_SECS = 180;  // an agent that waits for longer is harder to overlook
constexpr uint32_t LEVEL_UP_MS = 6000;
constexpr uint32_t BADGE_MS = 8000;
constexpr uint32_t PARTY_MS = 12000;
constexpr uint32_t TOAST_MS = 1800;
constexpr uint32_t NEWS_MS = 10000;  // a toast that nobody asked for has to last longer
constexpr uint32_t LINK_TIMEOUT_MS = 45000;       // the Mac sends every ~10 s
constexpr uint32_t SLEEP_AFTER_MS = 2 * 60000;    // without a link: dim, and sleep
constexpr uint32_t DARK_AFTER_MS = 30 * 60000;    // without a link: switch the screen off

constexpr float WARN_PCT = 75.0f;
constexpr float CRIT_PCT = 90.0f;

enum class Screen : uint8_t {
  Boot, Asleep, Ask, Party, LevelUp, NewBadge, Work, Parked, Usage, Today, Badges, Tower, Oracle
};
Screen screenFor(const Model& m);
const char* screenName(Screen s);

// The page a tap leads to from the present screen: usage (unless that is what it shows), today,
// badges, the game, the crystal ball, and back.
Page pageAfterTap(const Model& m);
uint32_t pageLasts(Page page);  // milliseconds until it closes by itself

enum class Light : uint8_t { Full, Dim, Off };
Light lightFor(const Model& m);

struct Led {
  uint8_t r, g, b;
};
Led ledFor(const Model& m);

int totalRunning(const Model& m);
bool windowExpired(const Window& w, uint32_t now);  // its reset time has passed: back to zero
bool runsOut(const Window& w, uint32_t now);        // on course to run out before it resets
float usedOf(const Window& w, uint32_t now);        // percent, 0 to 100
float fullest(const Model& m);                      // usage of the fullest window there is

// Where there is no room for everything, each account gets one gauge, for the limit there is least
// left of. A single account gets one for each of its limits instead.
struct Gauge {
  const Provider* account;
  const char* name;       // the account's, or the limit's own
  const Window* windows;  // the limits it stands for...
  int count;              // ...and how many those are
  const Window* limit;    // the fullest of them, null if there are none
  bool ofAccount() const { return name == account->name; }
};
constexpr int MAX_GAUGES = MAX_PROVIDERS > MAX_WINDOWS ? MAX_PROVIDERS : MAX_WINDOWS;
int gaugesFor(const Model& m, Gauge* out);  // returns how many there are

// Milliseconds between redraws of the present screen when nothing has changed.
uint32_t frameInterval(const Model& m);
// How far the rocket has got, from 0 to 4: that goes by how long the longest run has taken.
uint8_t stopFor(const Model& m);
bool flying(const Model& m);     // in space, or on the way there or back
float altitude(const Model& m);  // from 0 on the pad to 1 in space
bool waitsLong(const Model& m);  // an agent, for input

enum class Press : uint8_t { None, Tap, DoubleTap, Hold };

// Turns the raw state of the button into presses. A tap is only certain once the time for
// a second one has passed.
class Button {
 public:
  Press update(bool down, uint32_t ms);
  bool wentDown() const { return wentDown_; }  // just now, whatever comes of it

 private:
  bool down_ = false;
  bool wentDown_ = false;
  bool used_ = false;     // this press has already been reported
  bool waiting_ = false;  // one tap so far; a second may follow
  uint32_t changedMs_ = 0;
  uint32_t tapMs_ = 0;
};
