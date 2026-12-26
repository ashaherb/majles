# The quality bar is the developer's

One agent owns how good the product looks and feels: the art director
(`.claude/agents/art-director.md`). The designer makes, the art director
judges, and the developer outranks both.

## The bar is written from their words

`art-direction/bar.md` holds what the developer praised and rejected, quoted,
each with a picture. The main session adds the line as soon as they judge
something they saw, and nobody else edits it.

While it holds no example, the main session asks for one to three: "Which
products or screens would you be proud to stand beside?" It goes in the same
message as the designer's directions, with three the designer names as the
default. Until they answer, those three stand under "Proposed": work can merge
against them, but no build is called ready to try. Only the developer's answer
moves one out of "Proposed".

## Every screen gets one of two verdicts

- A change to what a user sees gets the art director's review of the built
  screen before it merges; a new screen's design gets one before it is built
  (at a week's pace, only the built one). v0, and a fix that restores an
  approved look, need none.
- The verdict is **Approved** or **Sent back**. A change the screen needs means
  Sent back; there is no approval with changes. One fault the developer
  may not mind is a `Doubt:` on an approved review: `majles try-check` prints
  it, the main session asks it with the try, and their answer joins the bar.
- Sent back means not merged. After two send-backs of one screen, the main
  session shows the developer ours beside the example, with one question.
- The try file names each review on its `Art review:` line, and
  `majles try-check` fails without an approved one.

## When the review misjudged them

They reject what was approved, or love what was sent back: the main session
adds a `Misjudged:` line to the bar, naming the review. The next one starts
there.

**Why:** in an earlier project the art director wrote its own bar. It sent back
7 of 52 reviews, 35 of them passed "with changes", and the developer still
found the product poor beside others'. A judge calibrated on the developer's
own reactions looks for what they will see.
