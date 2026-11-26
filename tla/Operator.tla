---- MODULE Operator ----
CONSTANT Streams

VARIABLES phase, enabled, alive, swIgn, btnStart, knob, edgeIgn, edgeCrank, screen, pending,
          seenStart, armed, reported, wanted, seenSw,
          freshStart, idleSince, last, flight, edgeOpen, unconfirmed, wantedBefore, wentOff, roseSw

inputs == <<enabled, alive, swIgn, btnStart, knob, edgeIgn, edgeCrank, screen>>
module == <<seenStart, armed, reported, wanted, seenSw>>
ghosts == <<freshStart, idleSince, wantedBefore, wentOff, roseSw>>
vars == <<phase, inputs, pending, module, ghosts, last, flight, edgeOpen, unconfirmed>>

KnobSignal == {"none", "idle", "open"}
ScreenAsk == {"none", "on", "off"}
PendingOwner == {"none", "button", "knob", "stop"}
Kind == {"none", "ign_on", "stop", "start", "start_off", "open", "idle"}
By == {"none", "ign", "start", "release", "knob"}
Told == {"unknown", "idle", "open"}
Flight == {"none", "open", "idle", "stop", "other"}
Quiet == [by |-> "none", kind |-> "none", pendingBefore |-> "none"]
Effect(command, open) == CASE command = "open" -> TRUE [] command \in {"idle", "stop"} -> FALSE [] OTHER -> open
FlightOf(kind) == IF kind \in {"open", "idle", "stop"} THEN kind ELSE "other"

Init ==
  /\ phase = "env"
  /\ enabled = FALSE
  /\ alive = FALSE
  /\ swIgn \in BOOLEAN
  /\ btnStart \in BOOLEAN
  /\ knob \in KnobSignal
  /\ edgeIgn = FALSE
  /\ edgeCrank = FALSE
  /\ screen = "none"
  /\ pending = "none"
  /\ seenStart = TRUE
  /\ armed = FALSE
  /\ reported = "unknown"
  /\ wanted = FALSE
  /\ seenSw = FALSE
  /\ freshStart = FALSE
  /\ idleSince = FALSE
  /\ wantedBefore = FALSE
  /\ wentOff = FALSE
  /\ roseSw = FALSE
  /\ last = Quiet
  /\ flight = "none"
  /\ edgeOpen = FALSE
  /\ unconfirmed = FALSE

Env ==
  /\ phase = "env"
  /\ enabled' \in BOOLEAN
  /\ alive' \in BOOLEAN
  /\ swIgn' \in BOOLEAN
  /\ btnStart' \in BOOLEAN
  /\ knob' \in KnobSignal
  /\ edgeIgn' \in BOOLEAN
  /\ edgeCrank' \in BOOLEAN
  /\ screen' \in ScreenAsk
  /\ pending' \in {pending, "none"}
  /\ freshStart' = (enabled /\ enabled' /\ ~btnStart /\ btnStart')
  /\ wentOff' = (enabled /\ swIgn /\ ~swIgn')
  /\ roseSw' = (swIgn' /\ (~enabled \/ ~swIgn))
  /\ \E outcome \in {"acked", "refused", "lost"} :
       LET resolves == pending # "none" /\ pending' = "none"
       IN /\ edgeOpen' = (IF ~alive' THEN FALSE ELSE IF resolves /\ outcome = "acked" THEN Effect(flight, edgeOpen) ELSE edgeOpen)
          /\ unconfirmed' = (resolves /\ pending = "knob" /\ outcome # "acked")
  /\ flight' = (IF pending' = "none" THEN "none" ELSE flight)
  /\ phase' = "step"
  /\ UNCHANGED <<module, last, idleSince, wantedBefore>>

Step ==
  /\ phase = "step"
  /\ \E resend \in {FALSE, Streams}, replacedArrived \in BOOLEAN :
       LET can == enabled /\ alive
           pressStart == enabled /\ btnStart /\ ~seenStart
           offAsked == screen = "off" \/ ~swIgn
           onAsked == (screen = "on" /\ alive) \/ swIgn # seenSw
           wanted1 == IF ~enabled \/ offAsked THEN FALSE ELSE IF onAsked THEN TRUE ELSE wanted
           armed1 == IF ~enabled \/ ~alive \/ knob = "none" \/ ~wanted1 THEN FALSE ELSE IF knob = "idle" THEN TRUE ELSE armed
           reported1 == IF ~can \/ unconfirmed THEN "unknown" ELSE reported
           wantOpen == knob = "open" /\ armed1
           openDue == wantOpen /\ pending = "none" /\ (reported1 # "open" \/ resend)
           idleDue == ~wantOpen /\ pending \notin {"button", "stop"} /\ reported1 # "idle"
           knobKind == IF ~can THEN "none" ELSE IF openDue THEN "open" ELSE IF idleDue THEN "idle" ELSE "none"
           stopDue == can /\ ~wanted1 /\ edgeIgn /\ pending # "stop"
           onDue == can /\ wanted1 /\ ~edgeIgn /\ pending \in {"none", "knob"}
           startDue == can /\ pressStart /\ wanted1
           releaseDue == can /\ ~btnStart /\ edgeCrank /\ pending \in {"none", "knob"}
           kind == IF stopDue THEN "stop" ELSE IF onDue THEN "ign_on" ELSE IF startDue THEN "start" ELSE IF releaseDue THEN "start_off" ELSE knobKind
           by == IF kind \in {"ign_on", "stop"} THEN "ign" ELSE IF kind = "start" THEN "start" ELSE IF kind = "start_off" THEN "release" ELSE IF kind = "none" THEN "none" ELSE "knob"
       IN
         /\ seenStart' = (IF enabled THEN btnStart ELSE TRUE)
         /\ armed' = armed1
         /\ wanted' = wanted1
         /\ seenSw' = (IF enabled THEN swIgn ELSE FALSE)
         /\ wantedBefore' = wanted
         /\ idleSince' = (IF ~enabled \/ ~alive \/ knob = "none" \/ ~wanted' THEN FALSE ELSE IF knob = "idle" THEN TRUE ELSE idleSince)
         /\ reported' = (CASE kind = "open" -> "open" [] kind = "idle" -> "idle" [] kind = "stop" -> "unknown" [] by \in {"start", "release"} /\ pending = "knob" -> "unknown" [] kind = "ign_on" /\ pending = "knob" -> "unknown" [] OTHER -> reported1)
         /\ pending' = (IF by = "none" THEN pending ELSE IF by = "knob" THEN "knob" ELSE IF kind = "stop" THEN "stop" ELSE "button")
         /\ last' = [by |-> by, kind |-> kind, pendingBefore |-> pending]
         /\ flight' = (IF by = "none" THEN flight ELSE FlightOf(kind))
         /\ edgeOpen' = (IF by # "none" /\ pending # "none" /\ replacedArrived THEN Effect(flight, edgeOpen) ELSE edgeOpen)
  /\ phase' = "env"
  /\ UNCHANGED <<inputs, freshStart, wentOff, roseSw, unconfirmed>>

Next == Env \/ Step

Spec == Init /\ [][Next]_vars

Stepped == phase = "env"

TypeOK ==
  /\ phase \in {"env", "step"}
  /\ enabled \in BOOLEAN /\ alive \in BOOLEAN /\ swIgn \in BOOLEAN /\ btnStart \in BOOLEAN
  /\ knob \in KnobSignal /\ edgeIgn \in BOOLEAN /\ edgeCrank \in BOOLEAN /\ pending \in PendingOwner
  /\ screen \in ScreenAsk /\ wanted \in BOOLEAN /\ seenSw \in BOOLEAN
  /\ seenStart \in BOOLEAN /\ armed \in BOOLEAN /\ reported \in Told
  /\ freshStart \in BOOLEAN /\ idleSince \in BOOLEAN
  /\ wantedBefore \in BOOLEAN /\ wentOff \in BOOLEAN /\ roseSw \in BOOLEAN
  /\ last \in [by : By, kind : Kind, pendingBefore : PendingOwner]
  /\ flight \in Flight /\ edgeOpen \in BOOLEAN /\ unconfirmed \in BOOLEAN

OnePressOneCommand ==
  Stepped /\ last.by = "start" => freshStart

PressIsNeverLost ==
  Stepped /\ freshStart /\ alive /\ wanted => last.by = "start" \/ last.kind = "ign_on"

RockerOnTurnsWantedOn ==
  Stepped /\ enabled /\ roseSw /\ screen # "off" => wanted

RockerOffMeansOff ==
  Stepped /\ ~swIgn => ~wanted

OffSwitchStops ==
  Stepped /\ enabled /\ alive /\ ~swIgn /\ edgeIgn => pending = "stop"

ScreenOffWins ==
  Stepped /\ screen = "off" => ~wanted

OnNeedsAnAsk ==
  Stepped /\ wanted /\ ~wantedBefore => enabled /\ swIgn /\ (roseSw \/ (screen = "on" /\ alive))

OffNeedsAnAsk ==
  Stepped /\ ~wanted /\ wantedBefore => ~enabled \/ wentOff \/ screen = "off"

WantedOnTurnsOn ==
  Stepped /\ enabled /\ alive /\ wanted /\ ~edgeIgn => pending \in {"stop", "button"}

OnOnlyWhenWanted ==
  Stepped /\ last.kind = "ign_on" => wanted /\ ~edgeIgn

OnWaitsItsAnswer ==
  Stepped /\ last.kind = "ign_on" => last.pendingBefore \in {"none", "knob"}

ReleasedButtonEndsCrank ==
  Stepped /\ enabled /\ alive /\ ~btnStart /\ edgeCrank => pending \in {"stop", "button"}

ReleaseOnlyWhenUp ==
  Stepped /\ last.kind = "start_off" => ~btnStart /\ edgeCrank

ReleaseWaitsItsAnswer ==
  Stepped /\ last.kind = "start_off" => last.pendingBefore \in {"none", "knob"}

WantedOffStops ==
  Stepped /\ enabled /\ alive /\ ~wanted /\ edgeIgn => pending = "stop"

StopOnlyWhenNotWanted ==
  Stepped /\ last.kind = "stop" => ~wanted /\ edgeIgn

QuietWhileOff ==
  Stepped /\ ~wanted => last.kind \in {"none", "stop", "start_off", "idle"}

StopWaitsItsAnswer ==
  Stepped /\ last.kind = "stop" => last.pendingBefore # "stop"

OffNeverLeftOpen ==
  Stepped /\ enabled /\ alive /\ ~wanted /\ edgeOpen => pending # "none"

SilentWhenOff == Stepped /\ last.kind # "none" => enabled /\ alive

KnobNeverPreempts == Stepped /\ last.by = "knob" => last.pendingBefore \notin {"button", "stop"}

OpenWaitsItsTurn == Stepped /\ last.kind = "open" => last.pendingBefore = "none"

OpenNeedsRealOpenSignal == Stepped /\ last.kind = "open" => knob = "open"

OpenOnlyAfterIdle == Stepped /\ last.kind = "open" => idleSince

LostKnobClosesThrottle ==
  Stepped /\ reported = "open" /\ knob # "open" => last.pendingBefore = "button" \/ last.by \in {"ign", "start", "release"}

EdgeNeverLeftOpen ==
  Stepped /\ enabled /\ alive /\ knob # "open" /\ edgeOpen => pending # "none"

EdgeOpened == edgeOpen
KnobCommandLost == unconfirmed
OpenSent == Stepped /\ last.kind = "open"
StopSent == Stepped /\ last.kind = "stop"
StartSent == Stepped /\ last.kind = "start"
IgnitionOnSent == Stepped /\ last.kind = "ign_on"
ReleaseSent == Stepped /\ last.kind = "start_off"
ReleaseWaited == Stepped /\ ~btnStart /\ edgeCrank /\ last.kind = "none" /\ last.pendingBefore = "button"
OnWaited == Stepped /\ wanted /\ ~edgeIgn /\ last.kind = "none" /\ last.pendingBefore = "button"
StopWaited == Stepped /\ ~wanted /\ edgeIgn /\ last.kind # "stop" /\ last.pendingBefore = "stop"
ScreenTurnedBackOn == Stepped /\ wanted /\ ~wantedBefore /\ screen = "on" /\ ~roseSw
ScreenStopHeldWithRockerOn == Stepped /\ enabled /\ alive /\ swIgn /\ ~wanted /\ ~wantedBefore /\ screen = "none"
RockerTurnedOnAtEnable == Stepped /\ wanted /\ ~wantedBefore /\ screen = "none" /\ last.kind = "ign_on"
IdleOnLostSignal == Stepped /\ last.kind = "idle" /\ knob = "none"
KnobWaitedForButton == Stepped /\ knob = "open" /\ armed /\ last.kind = "none" /\ last.pendingBefore = "button"
====
