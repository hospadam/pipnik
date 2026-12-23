#include "oracle.h"

namespace {

// Up to 31 letters each, and what is on either side of the space nearest to the middle goes on
// a line of its own.
const char* const ANSWERS[] = {
    "Yes!",
    "Ship it!",
    "No. Meow.",
    "Definitely.",
    "Absolutely not.",
    "Not on a Friday.",
    "After a coffee.",
    "Ask the tests.",
    "Read the logs.",
    "It's always DNS.",
    "Clear the cache.",
    "Turn it off and on.",
    "Works on my machine.",
    "Only behind a flag.",
    "Looks good to me.",
    "Revert it.",
    "Sleep on it.",
    "One more prompt.",
    "Let an agent do it.",
    "Do it by hand.",
    "The duck says yes.",
    "Commit first.",
    "Signs point to main.",
    "Pet a cat, then yes.",
};
constexpr uint32_t COUNT = sizeof(ANSWERS) / sizeof(ANSWERS[0]);

}  // namespace

void Oracle::ask(uint32_t ms) {
  const uint32_t luck = (ms ^ (ms >> 7)) * 2654435761u >> 12;
  // Never the same one twice in a row.
  answer_ = asked_ ? (answer_ + 1 + luck % (COUNT - 1)) % COUNT : luck % COUNT;
  asked_ = true;
  askedMs_ = ms;
}

const char* Oracle::answer() const { return ANSWERS[answer_]; }
