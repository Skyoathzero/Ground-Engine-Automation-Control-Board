---- MODULE Operator ----
CONSTANT Streams

VARIABLES phase, enabled, alive, swIgn, btnStart, knob, edgeIgn, pending,
          seenIgn, seenStart, swArmed, armed, reported,
          freshOn, freshStart, offSince, idleSince, last, flight, edgeOpen, unconfirmed

inputs == <<enabled, alive, swIgn, btnStart, knob, edgeIgn>>
module == <<seenIgn, seenStart, swArmed, armed, reported>>
vars == <<phase, inputs, pending, module, freshOn, freshStart, offSince, idleSince, last, flight, edgeOpen, unconfirmed>>

KnobSignal == {"none", "idle", "open"}
PendingOwner == {"none", "button", "knob", "stop"}
Kind == {"none", "ign_on", "stop", "start", "open", "idle"}
By == {"none", "ign", "start", "knob"}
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
  /\ pending = "none"
  /\ seenIgn = TRUE
  /\ seenStart = TRUE
  /\ swArmed = FALSE
  /\ armed = FALSE
  /\ reported = "unknown"
  /\ freshOn = FALSE
  /\ freshStart = FALSE
  /\ offSince = FALSE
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
  /\ pending' \in {pending, "none"}
  /\ freshOn' = (enabled /\ enabled' /\ ~swIgn /\ swIgn')
  /\ freshStart' = (enabled /\ enabled' /\ ~btnStart /\ btnStart')
  /\ offSince' = (IF ~enabled' \/ ~alive' THEN FALSE ELSE IF ~swIgn' THEN TRUE ELSE offSince)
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
           flipOn == enabled /\ swIgn /\ ~seenIgn
           pressStart == enabled /\ btnStart /\ ~seenStart
           swArmed1 == IF ~can THEN FALSE ELSE IF ~swIgn THEN TRUE ELSE swArmed
           armed1 == IF ~enabled \/ ~alive \/ knob = "none" \/ ~swIgn THEN FALSE ELSE IF knob = "idle" THEN TRUE ELSE armed
           reported1 == IF ~can \/ unconfirmed THEN "unknown" ELSE reported
           wantOpen == knob = "open" /\ armed1
           openDue == wantOpen /\ pending = "none" /\ (reported1 # "open" \/ resend)
           idleDue == ~wantOpen /\ pending \notin {"button", "stop"} /\ reported1 # "idle"
           knobKind == IF ~can THEN "none" ELSE IF openDue THEN "open" ELSE IF idleDue THEN "idle" ELSE "none"
           stopDue == can /\ ~swIgn /\ edgeIgn /\ pending # "stop"
           onDue == can /\ flipOn /\ swArmed
           startDue == can /\ pressStart /\ swIgn
           kind == IF stopDue THEN "stop" ELSE IF onDue THEN "ign_on" ELSE IF startDue THEN "start" ELSE knobKind
           by == IF kind \in {"ign_on", "stop"} THEN "ign" ELSE IF kind = "start" THEN "start" ELSE IF kind = "none" THEN "none" ELSE "knob"
       IN
         /\ seenIgn' = (IF enabled THEN swIgn ELSE TRUE)
         /\ seenStart' = (IF enabled THEN btnStart ELSE TRUE)
         /\ swArmed' = swArmed1
         /\ armed' = armed1
         /\ reported' = (CASE kind = "open" -> "open" [] kind = "idle" -> "idle" [] kind = "stop" -> "unknown" [] by = "start" /\ pending = "knob" -> "unknown" [] kind = "ign_on" /\ pending = "knob" -> "unknown" [] OTHER -> reported1)
         /\ pending' = (IF by = "none" THEN pending ELSE IF by = "knob" THEN "knob" ELSE IF kind = "stop" THEN "stop" ELSE "button")
         /\ last' = [by |-> by, kind |-> kind, pendingBefore |-> pending]
         /\ flight' = (IF by = "none" THEN flight ELSE FlightOf(kind))
         /\ edgeOpen' = (IF by # "none" /\ pending # "none" /\ replacedArrived THEN Effect(flight, edgeOpen) ELSE edgeOpen)
  /\ phase' = "env"
  /\ UNCHANGED <<inputs, freshOn, freshStart, offSince, idleSince, unconfirmed>>

Next == Env \/ Step

Spec == Init /\ [][Next]_vars

Stepped == phase = "env"

TypeOK ==
  /\ phase \in {"env", "step"}
  /\ enabled \in BOOLEAN /\ alive \in BOOLEAN /\ swIgn \in BOOLEAN /\ btnStart \in BOOLEAN
  /\ knob \in KnobSignal /\ edgeIgn \in BOOLEAN /\ pending \in PendingOwner
  /\ seenIgn \in BOOLEAN /\ seenStart \in BOOLEAN /\ swArmed \in BOOLEAN /\ armed \in BOOLEAN
  /\ reported \in Told
  /\ freshOn \in BOOLEAN /\ freshStart \in BOOLEAN /\ offSince \in BOOLEAN /\ idleSince \in BOOLEAN
  /\ last \in [by : By, kind : Kind, pendingBefore : PendingOwner]
  /\ flight \in Flight /\ edgeOpen \in BOOLEAN /\ unconfirmed \in BOOLEAN

OnePressOneCommand ==
  Stepped => /\ (last.kind = "ign_on" => freshOn /\ offSince)
             /\ (last.by = "start" => freshStart)

PressIsNeverLost ==
  Stepped => /\ (freshOn /\ alive /\ offSince => last.kind = "ign_on")
             /\ (freshStart /\ alive /\ swIgn /\ ~(freshOn /\ offSince) => last.by = "start")

OffSwitchStops ==
  Stepped /\ enabled /\ alive /\ ~swIgn /\ edgeIgn => pending = "stop"

StopOnlyFromOffSwitch ==
  Stepped /\ last.kind = "stop" => ~swIgn /\ edgeIgn

QuietWhileOff ==
  Stepped /\ ~swIgn => last.kind \in {"none", "stop", "idle"}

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
  Stepped /\ reported = "open" /\ knob # "open" => last.pendingBefore = "button" \/ last.by \in {"ign", "start"}

EdgeNeverLeftOpen ==
  Stepped /\ enabled /\ alive /\ knob # "open" /\ edgeOpen => pending # "none"

EdgeOpened == edgeOpen
KnobCommandLost == unconfirmed
OpenSent == Stepped /\ last.kind = "open"
StopSent == Stepped /\ last.kind = "stop"
StartSent == Stepped /\ last.kind = "start"
IgnitionOnSent == Stepped /\ last.kind = "ign_on"
FlipIgnored == Stepped /\ freshOn /\ alive /\ ~offSince /\ last.kind # "ign_on"
StopWaited == Stepped /\ ~swIgn /\ edgeIgn /\ last.kind # "stop" /\ last.pendingBefore = "stop"
IdleOnLostSignal == Stepped /\ last.kind = "idle" /\ knob = "none"
KnobWaitedForButton == Stepped /\ knob = "open" /\ armed /\ last.kind = "none" /\ last.pendingBefore = "button"
====
