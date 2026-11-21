---- MODULE EdgeSafety ----
EXTENDS Naturals

CONSTANTS CrankLimit, Rest, MaxAttempts, LinkTimeout

VARIABLES ign, owner, starter, crankTicks, restLeft, attempts, locked, silence,
          throttle, throttleOwner, latch, ran, input,
          ghostOn, ghostQuiet, ghostFails, ghostSilence, ghostBegan, ghostLost

ctl == <<ign, owner, starter, crankTicks, restLeft, attempts, locked, silence,
         throttle, throttleOwner, latch, ran>>
ghosts == <<ghostOn, ghostQuiet, ghostFails, ghostSilence, ghostBegan, ghostLost>>
vars == <<ctl, input, ghosts>>

Sources == {"local", "remote"}
Owners == Sources \cup {"none"}
Kinds == {"none", "ign_on", "ign_off", "start", "stop", "jog_on", "jog_off",
          "throttle_open", "throttle_idle", "release"}
Rpms == {"zero", "turning", "caught", "soft", "hard"}
Running == {"caught", "soft", "hard"}
Inputs == [rpm : Rpms, heartbeat : BOOLEAN, kind : Kinds, src : Sources, button : BOOLEAN]
Began == [crank : BOOLEAN, jog : BOOLEAN, src : Sources, quiet : 0..Rest, fails : 0..MaxAttempts]

Min(a, b) == IF a < b THEN a ELSE b

Init ==
  /\ ign = FALSE
  /\ owner = "none"
  /\ starter = "off"
  /\ crankTicks = 0
  /\ restLeft = 0
  /\ attempts = 0
  /\ locked = FALSE
  /\ silence = LinkTimeout
  /\ throttle = "idle"
  /\ throttleOwner = "none"
  /\ latch = FALSE
  /\ ran = FALSE
  /\ input = [rpm |-> "zero", heartbeat |-> FALSE, kind |-> "none", src |-> "local", button |-> FALSE]
  /\ ghostOn = 0
  /\ ghostQuiet = Rest
  /\ ghostFails = 0
  /\ ghostSilence = LinkTimeout
  /\ ghostBegan = [crank |-> FALSE, jog |-> FALSE, src |-> "local", quiet |-> Rest, fails |-> 0]
  /\ ghostLost = FALSE

Step(i) ==
  LET silence1 == IF i.heartbeat THEN 0 ELSE Min(silence + 1, LinkTimeout)
      linkLost == silence1 >= LinkTimeout
      remoteOk == i.src = "local" \/ ~linkLost
      turning == i.rpm # "zero"
      running == i.rpm \in Running
      rest1 == IF restLeft > 0 THEN restLeft - 1 ELSE 0
      stop == i.kind = "stop"
      ignOn == i.kind = "ign_on" /\ remoteOk /\ i.rpm # "hard"
      ignOff == i.kind = "ign_off"
      ign1 == IF stop \/ ignOff THEN FALSE ELSE IF ignOn THEN TRUE ELSE ign
      owner1 == IF stop \/ ignOff THEN "none" ELSE IF ignOn THEN i.src ELSE owner
      startOk == i.kind = "start" /\ ign1 /\ starter = "off" /\ ~turning /\ rest1 = 0 /\ ~locked /\ attempts < MaxAttempts /\ remoteOk
      jogOk == i.kind = "jog_on" /\ i.src = "local" /\ starter = "off" /\ ~turning
      began == startOk \/ jogOk
      starter1 == IF stop THEN "off"
                  ELSE IF startOk THEN "crank"
                  ELSE IF jogOk THEN "jog"
                  ELSE IF i.kind = "jog_off" /\ starter = "jog" THEN "off"
                  ELSE IF i.kind = "release" /\ starter = "crank" THEN "off"
                  ELSE starter
      ticks1 == IF began THEN 0 ELSE crankTicks
      lostSignal == ran /\ ~turning
      kill == i.rpm = "hard" \/ lostSignal \/ (owner1 = "remote" /\ linkLost)
      ign2 == ign1 /\ ~kill
      owner2 == IF ign2 THEN owner1 ELSE "none"
      timedOut == starter1 # "off" /\ ticks1 >= CrankLimit
      crankEnds == starter1 = "crank" /\ (running \/ timedOut \/ ~ign2)
      jogEnds == starter1 = "jog" /\ (running \/ timedOut)
      starter2 == IF crankEnds \/ jogEnds THEN "off" ELSE starter1
      endedCrank == (starter = "crank" \/ starter1 = "crank") /\ starter2 = "off"
      success == endedCrank /\ running
      attempts1 == IF success THEN 0 ELSE IF endedCrank THEN Min(attempts + 1, MaxAttempts) ELSE attempts
      locked1 == locked \/ attempts1 >= MaxAttempts
      endedStarter == (starter # "off" \/ starter1 # "off") /\ starter2 = "off"
      rest2 == IF endedStarter THEN Rest ELSE rest1
      ticks2 == IF starter2 = "off" THEN 0 ELSE ticks1 + 1
      throttleOpen == i.kind = "throttle_open" /\ ~latch /\ remoteOk /\ ~stop
      latch1 == IF i.kind = "throttle_idle" THEN FALSE ELSE latch
      throttle1 == IF stop \/ i.kind = "throttle_idle" THEN "idle"
                   ELSE IF throttleOpen THEN "open"
                   ELSE throttle
      throttleOwner1 == IF throttle1 = "idle" THEN "none"
                        ELSE IF throttleOpen THEN i.src
                        ELSE throttleOwner
      trip == i.button \/ i.rpm \in {"soft", "hard"} \/ lostSignal
      forceIdle == trip \/ (throttleOwner1 = "remote" /\ linkLost)
      throttle2 == IF forceIdle THEN "idle" ELSE throttle1
      latch2 == latch1 \/ trip
      throttleOwner2 == IF throttle2 = "idle" THEN "none" ELSE throttleOwner1
      ran1 == IF running THEN TRUE ELSE IF ~turning THEN FALSE ELSE ran
  IN
  /\ ign' = ign2
  /\ owner' = owner2
  /\ starter' = starter2
  /\ crankTicks' = ticks2
  /\ restLeft' = rest2
  /\ attempts' = attempts1
  /\ locked' = locked1
  /\ silence' = silence1
  /\ throttle' = throttle2
  /\ throttleOwner' = throttleOwner2
  /\ latch' = latch2
  /\ ran' = ran1
  /\ input' = i
  /\ ghostOn' = IF starter2 # "off" THEN Min(ghostOn + 1, CrankLimit + 1) ELSE 0
  /\ ghostQuiet' = IF starter2 # "off" THEN 0 ELSE Min(ghostQuiet + 1, Rest)
  /\ ghostFails' = IF success THEN 0
                   ELSE IF endedCrank THEN Min(ghostFails + 1, MaxAttempts)
                   ELSE ghostFails
  /\ ghostSilence' = IF i.heartbeat THEN 0 ELSE Min(ghostSilence + 1, LinkTimeout)
  /\ ghostBegan' = [crank |-> startOk, jog |-> jogOk, src |-> i.src, quiet |-> ghostQuiet, fails |-> ghostFails]
  /\ ghostLost' = lostSignal

Next == \E i \in Inputs : Step(i)

Spec == Init /\ [][Next]_vars

TypeOK ==
  /\ ign \in BOOLEAN
  /\ owner \in Owners
  /\ starter \in {"off", "crank", "jog"}
  /\ crankTicks \in 0..CrankLimit
  /\ restLeft \in 0..Rest
  /\ attempts \in 0..MaxAttempts
  /\ locked \in BOOLEAN
  /\ silence \in 0..LinkTimeout
  /\ throttle \in {"idle", "open"}
  /\ throttleOwner \in Owners
  /\ latch \in BOOLEAN
  /\ ran \in BOOLEAN
  /\ input \in Inputs
  /\ ghostBegan \in Began

StarterTimeCap == ghostOn <= CrankLimit
NoStarterWhileRunning == input.rpm \in Running => starter = "off"
CrankNeedsIgnition == starter = "crank" => ign
RestRespected == ghostBegan.crank => ghostBegan.quiet >= Rest
AttemptCap == ghostBegan.crank => ghostBegan.fails < MaxAttempts
RemoteIgnitionNeedsLink == (ign /\ owner = "remote") => ghostSilence < LinkTimeout
RemoteThrottleNeedsLink == throttleOwner = "remote" => ghostSilence < LinkTimeout
StopWins == input.kind = "stop" => (~ign /\ starter = "off" /\ throttle = "idle")
HardOverspeedKills == input.rpm = "hard" => (~ign /\ throttle = "idle")
SoftOverspeedIdles == input.rpm = "soft" => (throttle = "idle" /\ latch)
JogIsLocal == ghostBegan.jog => ghostBegan.src = "local"
LatchHoldsIdle == latch => throttle = "idle"
ButtonIdles == input.button => (throttle = "idle" /\ latch)
SignalLossKills == ghostLost => (~ign /\ throttle = "idle")
IgnitionHasOwner == ign <=> owner # "none"
ReleaseEndsCrank == input.kind = "release" => starter # "crank"

Locked == locked
CrankAtLimit == starter = "crank" /\ crankTicks = CrankLimit
RemoteIgnition == ign /\ owner = "remote"
RemoteThrottle == throttle = "open" /\ throttleOwner = "remote"
JogOn == starter = "jog"
Latched == latch
ReleaseStoppedCrank == input.kind = "release" /\ starter = "off" /\ restLeft = Rest /\ ign
====
