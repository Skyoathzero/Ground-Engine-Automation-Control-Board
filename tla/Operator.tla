---- MODULE Operator ----
CONSTANT Streams

VARIABLES phase, enabled, alive, btnIgn, btnStart, knob, edgeIgn, pending,
          seenIgn, seenStart, armed, reported,
          freshIgn, freshStart, idleSince, last, flight, edgeOpen, unconfirmed

inputs == <<enabled, alive, btnIgn, btnStart, knob, edgeIgn>>
module == <<seenIgn, seenStart, armed, reported>>
vars == <<phase, inputs, pending, module, freshIgn, freshStart, idleSince, last, flight, edgeOpen, unconfirmed>>

KnobSignal == {"none", "idle", "open"}
PendingOwner == {"none", "button", "knob"}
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
  /\ btnIgn \in BOOLEAN
  /\ btnStart \in BOOLEAN
  /\ knob \in KnobSignal
  /\ edgeIgn = FALSE
  /\ pending = "none"
  /\ seenIgn = TRUE
  /\ seenStart = TRUE
  /\ armed = FALSE
  /\ reported = "unknown"
  /\ freshIgn = FALSE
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
  /\ btnIgn' \in BOOLEAN
  /\ btnStart' \in BOOLEAN
  /\ knob' \in KnobSignal
  /\ edgeIgn' \in BOOLEAN
  /\ pending' \in {pending, "none"}
  /\ freshIgn' = (enabled /\ enabled' /\ ~btnIgn /\ btnIgn')
  /\ freshStart' = (enabled /\ enabled' /\ ~btnStart /\ btnStart')
  /\ idleSince' = (IF ~enabled' \/ ~alive' \/ knob' = "none" THEN FALSE ELSE IF knob' = "idle" THEN TRUE ELSE idleSince)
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
           pressIgn == enabled /\ btnIgn /\ ~seenIgn
           pressStart == enabled /\ btnStart /\ ~seenStart
           armed1 == IF ~enabled \/ ~alive \/ knob = "none" THEN FALSE ELSE IF knob = "idle" THEN TRUE ELSE armed
           reported1 == IF ~can \/ unconfirmed THEN "unknown" ELSE reported
           wantOpen == knob = "open" /\ armed1
           openDue == wantOpen /\ pending = "none" /\ (reported1 # "open" \/ resend)
           idleDue == ~wantOpen /\ pending # "button" /\ reported1 # "idle"
           knobKind == IF ~can THEN "none" ELSE IF openDue THEN "open" ELSE IF idleDue THEN "idle" ELSE "none"
           ignKind == IF edgeIgn THEN "stop" ELSE "ign_on"
           kind == IF can /\ pressIgn THEN ignKind ELSE IF can /\ pressStart THEN "start" ELSE knobKind
           by == IF kind \in {"ign_on", "stop"} THEN "ign" ELSE IF kind = "start" THEN "start" ELSE IF kind = "none" THEN "none" ELSE "knob"
       IN
         /\ seenIgn' = (IF enabled THEN btnIgn ELSE TRUE)
         /\ seenStart' = (IF enabled THEN btnStart ELSE TRUE)
         /\ armed' = (IF kind = "stop" THEN FALSE ELSE armed1)
         /\ reported' = (CASE kind = "open" -> "open" [] kind = "idle" -> "idle" [] kind = "stop" -> "unknown" [] by = "start" /\ pending = "knob" -> "unknown" [] kind = "ign_on" /\ pending = "knob" -> "unknown" [] OTHER -> reported1)
         /\ pending' = (IF by = "none" THEN pending ELSE IF by = "knob" THEN "knob" ELSE "button")
         /\ last' = [by |-> by, kind |-> kind, pendingBefore |-> pending]
         /\ idleSince' = (IF kind = "stop" THEN FALSE ELSE idleSince)
         /\ flight' = (IF by = "none" THEN flight ELSE FlightOf(kind))
         /\ edgeOpen' = (IF by # "none" /\ pending # "none" /\ replacedArrived THEN Effect(flight, edgeOpen) ELSE edgeOpen)
  /\ phase' = "env"
  /\ UNCHANGED <<inputs, freshIgn, freshStart, unconfirmed>>

Next == Env \/ Step

Spec == Init /\ [][Next]_vars

Stepped == phase = "env"

TypeOK ==
  /\ phase \in {"env", "step"}
  /\ enabled \in BOOLEAN /\ alive \in BOOLEAN /\ btnIgn \in BOOLEAN /\ btnStart \in BOOLEAN
  /\ knob \in KnobSignal /\ edgeIgn \in BOOLEAN /\ pending \in PendingOwner
  /\ seenIgn \in BOOLEAN /\ seenStart \in BOOLEAN /\ armed \in BOOLEAN /\ reported \in Told
  /\ freshIgn \in BOOLEAN /\ freshStart \in BOOLEAN /\ idleSince \in BOOLEAN
  /\ last \in [by : By, kind : Kind, pendingBefore : PendingOwner]
  /\ flight \in Flight /\ edgeOpen \in BOOLEAN /\ unconfirmed \in BOOLEAN

OnePressOneCommand ==
  Stepped => /\ (last.by = "ign" => freshIgn)
             /\ (last.by = "start" => freshStart)

PressIsNeverLost ==
  Stepped => /\ (freshIgn /\ alive => last.by = "ign")
             /\ (freshStart /\ alive /\ ~freshIgn => last.by = "start")

GreenButtonMeaning ==
  Stepped /\ last.by = "ign" => last.kind = (IF edgeIgn THEN "stop" ELSE "ign_on")

SilentWhenOff == Stepped /\ last.kind # "none" => enabled /\ alive

KnobNeverPreempts == Stepped /\ last.by = "knob" => last.pendingBefore # "button"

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
IdleOnLostSignal == Stepped /\ last.kind = "idle" /\ knob = "none"
KnobWaitedForButton == Stepped /\ knob = "open" /\ armed /\ last.kind = "none" /\ last.pendingBefore = "button"
====
