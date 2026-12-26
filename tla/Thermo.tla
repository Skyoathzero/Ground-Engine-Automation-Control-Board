---- MODULE Thermo ----
EXTENDS Integers

CONSTANTS ReadEvery, StaleAfter, MaxTime, MaxReads, AllWords

VARIABLES now, taken, word, takenAt, reads, hasPrev, prevAt

sample == <<taken, word, takenAt>>
history == <<reads, hasPrev, prevAt>>
vars == <<now, sample, history>>

States == {"none", "ok", "open", "stale"}

Bit15(w) == (w \div 32768) % 2
Bit2(w) == (w \div 4) % 2
Bit1(w) == (w \div 2) % 2
Bits14to3(w) == (w \div 8) % 4096

SampleWords ==
  {b15 * 32768 + t * 8 + b2 * 4 + b1 * 2 + b0 :
    b15 \in {0, 1}, t \in {0, 1, 4095}, b2 \in {0, 1}, b1 \in {0, 1}, b0 \in {0, 1}}

Words == IF AllWords THEN 0..65535 ELSE SampleWords

BadWord(w) == w \div 2 = 0 \/ Bit15(w) = 1 \/ Bit1(w) = 1

ReadDue == ~taken \/ (now - takenAt >= ReadEvery)

Report ==
  IF ~taken THEN [state |-> "none", quarterC |-> 0]
  ELSE IF BadWord(word) THEN [state |-> "none", quarterC |-> 0]
  ELSE IF Bit2(word) = 1 THEN [state |-> "open", quarterC |-> 0]
  ELSE IF now - takenAt > StaleAfter THEN [state |-> "stale", quarterC |-> 0]
  ELSE [state |-> "ok", quarterC |-> Bits14to3(word)]

Init ==
  /\ now = 0
  /\ taken = FALSE
  /\ word \in (IF AllWords THEN {0} ELSE SampleWords)
  /\ takenAt = 0
  /\ reads = 0
  /\ hasPrev = FALSE
  /\ prevAt = 0

Tick ==
  /\ now < MaxTime
  /\ now' = now + 1
  /\ UNCHANGED <<sample, history>>

Read ==
  /\ reads < MaxReads
  /\ ReadDue
  /\ \E w \in Words :
       /\ taken' = TRUE
       /\ word' = w
       /\ takenAt' = now
       /\ reads' = reads + 1
       /\ hasPrev' = taken
       /\ prevAt' = IF taken THEN takenAt ELSE 0
  /\ UNCHANGED now

Next ==
  \/ Tick
  \/ Read
  \/ (now = MaxTime /\ UNCHANGED vars)

Spec == Init /\ [][Next]_vars

TypeOK ==
  /\ now \in 0..MaxTime
  /\ taken \in BOOLEAN
  /\ word \in 0..65535
  /\ takenAt \in 0..MaxTime
  /\ reads \in 0..MaxReads
  /\ hasPrev \in BOOLEAN
  /\ prevAt \in 0..MaxTime
  /\ Report.state \in States
  /\ Report.quarterC \in 0..4095
  /\ (Report.state # "ok" => Report.quarterC = 0)

ReadingNeedsGoodWord ==
  Report.state = "ok" =>
    /\ taken
    /\ Bit15(word) = 0
    /\ Bit2(word) = 0
    /\ Bit1(word) = 0
    /\ Bits14to3(word) # 0

OpenIsReported ==
  (taken /\ Bit15(word) = 0 /\ Bit1(word) = 0 /\ Bit2(word) = 1) =>
    Report.state = "open"

DecodeIsExact ==
  Report.state = "ok" => Report.quarterC = Bits14to3(word)

ReadingIsFresh ==
  /\ (Report.state = "ok" => taken /\ now - takenAt <= StaleAfter)
  /\ (Report.state = "stale" => taken /\ now - takenAt > StaleAfter)
  /\ (taken /\ Bit15(word) = 0 /\ Bit2(word) = 0 /\ Bit1(word) = 0 /\ Bits14to3(word) # 0 /\ now - takenAt > StaleAfter
        => Report.state = "stale")

NothingBeforeFirstRead ==
  ~taken => Report.state = "none"

ReadSpacing ==
  hasPrev => takenAt - prevAt >= ReadEvery

ReachedNone == Report.state = "none"
ReachedOk == Report.state = "ok"
ReachedOpen == Report.state = "open"
ReachedStale == Report.state = "stale"
ReachedTwoReads == hasPrev
====
