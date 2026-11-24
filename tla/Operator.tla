---- MODULE Operator ----
CONSTANT Streams

VARIABLES phase, enabled, alive, swIgn, btnStart, knob, edgeIgn, edgeCrank, pending,
          seenStart, armed, reported,
          freshStart, idleSince, last, flight, edgeOpen, unconfirmed

inputs == <<enabled, alive, swIgn, btnStart, knob, edgeIgn, edgeCrank>>
module == <<seenStart, armed, reported>>
vars == <<phase, inputs, pending, module, freshStart, idleSince, last, flight, edgeOpen, unconfirmed>>

KnobSignal == {"none", "idle", "open"}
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
  /\ pending = "none"
  /\ seenStart = TRUE
  /\ armed = FALSE
  /\ reported = "unknown"
  /\ freshStart = FALSE
  /\ idleSince = FALSE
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
  /\ pending' \in {pending, "none"}
  /\ freshStart' = (enabled /\ enabled' /\ ~btnStart /\ btnStart')
  /\ idleSince' = (IF ~enabled' \/ ~alive' \/ knob' = "none" \/ ~swIgn' THEN FALSE ELSE IF knob' = "idle" THEN TRUE ELSE idleSince)
  /\ \E outcome \in {"acked", "refused", "lost"} :
       LET resolves == pending # "none" /\ pending' = "none"
       IN /\ edgeOpen' = (IF ~alive' THEN FALSE ELSE IF resolves /\ outcome = "acked" THEN Effect(flight, edgeOpen) ELSE edgeOpen)
          /\ unconfirmed' = (resolves /\ pending = "knob" /\ outcome # "acked")
  /\ flight' = (IF pending' = "none" THEN "none" ELSE flight)
  /\ phase' = "step"
  /\ UNCHANGED <<module, last>>

Step ==
  /\ phase = "step"
  /\ \E resend \in {FALSE, Streams}, replacedArrived \in BOOLEAN :
       LET can == enabled /\ alive
           pressStart == enabled /\ btnStart /\ ~seenStart
           armed1 == IF ~enabled \/ ~alive \/ knob = "none" \/ ~swIgn THEN FALSE ELSE IF knob = "idle" THEN TRUE ELSE armed
           reported1 == IF ~can \/ unconfirmed THEN "unknown" ELSE reported
           wantOpen == knob = "open" /\ armed1
           openDue == wantOpen /\ pending = "none" /\ (reported1 # "open" \/ resend)
           idleDue == ~wantOpen /\ pending \notin {"button", "stop"} /\ reported1 # "idle"
           knobKind == IF ~can THEN "none" ELSE IF openDue THEN "open" ELSE IF idleDue THEN "idle" ELSE "none"
           stopDue == can /\ ~swIgn /\ edgeIgn /\ pending # "stop"
           onDue == can /\ swIgn /\ ~edgeIgn /\ pending \in {"none", "knob"}
           startDue == can /\ pressStart /\ swIgn
           releaseDue == can /\ ~btnStart /\ edgeCrank /\ pending \in {"none", "knob"}
           kind == IF stopDue THEN "stop" ELSE IF onDue THEN "ign_on" ELSE IF startDue THEN "start" ELSE IF releaseDue THEN "start_off" ELSE knobKind
           by == IF kind \in {"ign_on", "stop"} THEN "ign" ELSE IF kind = "start" THEN "start" ELSE IF kind = "start_off" THEN "release" ELSE IF kind = "none" THEN "none" ELSE "knob"
       IN
         /\ seenStart' = (IF enabled THEN btnStart ELSE TRUE)
         /\ armed' = armed1
         /\ reported' = (CASE kind = "open" -> "open" [] kind = "idle" -> "idle" [] kind = "stop" -> "unknown" [] by \in {"start", "release"} /\ pending = "knob" -> "unknown" [] kind = "ign_on" /\ pending = "knob" -> "unknown" [] OTHER -> reported1)
         /\ pending' = (IF by = "none" THEN pending ELSE IF by = "knob" THEN "knob" ELSE IF kind = "stop" THEN "stop" ELSE "button")
         /\ last' = [by |-> by, kind |-> kind, pendingBefore |-> pending]
         /\ flight' = (IF by = "none" THEN flight ELSE FlightOf(kind))
         /\ edgeOpen' = (IF by # "none" /\ pending # "none" /\ replacedArrived THEN Effect(flight, edgeOpen) ELSE edgeOpen)
  /\ phase' = "env"
  /\ UNCHANGED <<inputs, freshStart, idleSince, unconfirmed>>

Next == Env \/ Step

Spec == Init /\ [][Next]_vars

Stepped == phase = "env"

TypeOK ==
  /\ phase \in {"env", "step"}
  /\ enabled \in BOOLEAN /\ alive \in BOOLEAN /\ swIgn \in BOOLEAN /\ btnStart \in BOOLEAN
  /\ knob \in KnobSignal /\ edgeIgn \in BOOLEAN /\ edgeCrank \in BOOLEAN /\ pending \in PendingOwner
  /\ seenStart \in BOOLEAN /\ armed \in BOOLEAN /\ reported \in Told
  /\ freshStart \in BOOLEAN /\ idleSince \in BOOLEAN
  /\ last \in [by : By, kind : Kind, pendingBefore : PendingOwner]
  /\ flight \in Flight /\ edgeOpen \in BOOLEAN /\ unconfirmed \in BOOLEAN

OnePressOneCommand ==
  Stepped /\ last.by = "start" => freshStart

PressIsNeverLost ==
  Stepped /\ freshStart /\ alive /\ swIgn => last.by = "start" \/ last.kind = "ign_on"

OnSwitchTurnsOn ==
  Stepped /\ enabled /\ alive /\ swIgn /\ ~edgeIgn => pending \in {"stop", "button"}

OnOnlyFromOnSwitch ==
  Stepped /\ last.kind = "ign_on" => swIgn /\ ~edgeIgn

OnWaitsItsAnswer ==
  Stepped /\ last.kind = "ign_on" => last.pendingBefore \in {"none", "knob"}

ReleasedButtonEndsCrank ==
  Stepped /\ enabled /\ alive /\ ~btnStart /\ edgeCrank => pending \in {"stop", "button"}

ReleaseOnlyWhenUp ==
  Stepped /\ last.kind = "start_off" => ~btnStart /\ edgeCrank

ReleaseWaitsItsAnswer ==
  Stepped /\ last.kind = "start_off" => last.pendingBefore \in {"none", "knob"}

OffSwitchStops ==
  Stepped /\ enabled /\ alive /\ ~swIgn /\ edgeIgn => pending = "stop"

StopOnlyFromOffSwitch ==
  Stepped /\ last.kind = "stop" => ~swIgn /\ edgeIgn

QuietWhileOff ==
  Stepped /\ ~swIgn => last.kind \in {"none", "stop", "start_off", "idle"}

StopWaitsItsAnswer ==
  Stepped /\ last.kind = "stop" => last.pendingBefore # "stop"

OffNeverLeftOpen ==
  Stepped /\ enabled /\ alive /\ ~swIgn /\ edgeOpen => pending # "none"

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
OnWaited == Stepped /\ swIgn /\ ~edgeIgn /\ last.kind = "none" /\ last.pendingBefore = "button"
StopWaited == Stepped /\ ~swIgn /\ edgeIgn /\ last.kind # "stop" /\ last.pendingBefore = "stop"
IdleOnLostSignal == Stepped /\ last.kind = "idle" /\ knob = "none"
KnobWaitedForButton == Stepped /\ knob = "open" /\ armed /\ last.kind = "none" /\ last.pendingBefore = "button"
====
