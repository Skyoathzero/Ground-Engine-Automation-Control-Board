---- MODULE Link ----
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS MaxTime, Fresh, Timeout, MaxId, MaxControlBoot, MaxEdgeBoot, MaxFrames

VARIABLES now, cBoot, cNext, cPending, cHeard, cResults,
          eBoot, eTick, eCtl, eAdopt, eLastId, eLastHeard,
          frames, issued, applied, aliveProof

control == <<cBoot, cNext, cPending, cHeard, cResults>>
edge == <<eBoot, eTick, eCtl, eAdopt, eLastId, eLastHeard>>
ghosts == <<issued, applied, aliveProof>>
vars == <<now, control, edge, frames, ghosts>>

None == [present |-> FALSE]
Pending(id, sentAt, eboot) == [present |-> TRUE, id |-> id, sentAt |-> sentAt, eboot |-> eboot]
Heard(boot, tick) == [present |-> TRUE, boot |-> boot, tick |-> tick]
Seen(tick) == [present |-> TRUE, tick |-> tick]
RoomToSend == Cardinality(frames) < MaxFrames

Init ==
  /\ now = 0
  /\ cBoot = 1
  /\ cNext = 1
  /\ cPending = None
  /\ cHeard = None
  /\ cResults = {}
  /\ eBoot = 1
  /\ eTick = 0
  /\ eCtl = 0
  /\ eAdopt = 0
  /\ eLastId = 0
  /\ eLastHeard = None
  /\ frames = {}
  /\ issued = {}
  /\ applied = <<>>
  /\ aliveProof = 0

Tick ==
  /\ now < MaxTime
  /\ now' = now + 1
  /\ eTick' = eTick + 1
  /\ UNCHANGED <<control, eBoot, eCtl, eAdopt, eLastId, eLastHeard, frames, ghosts>>

EdgeTelemetry ==
  /\ RoomToSend
  /\ frames' = frames \cup {[type |-> "telemetry", eboot |-> eBoot, tick |-> eTick,
                             cboot |-> eCtl, lastId |-> eLastId]}
  /\ UNCHANGED <<now, control, edge, ghosts>>

ControlHear(f) ==
  /\ f.type = "telemetry"
  /\ cHeard' = IF ~cHeard.present \/ cHeard.boot # f.eboot \/ f.tick > cHeard.tick
               THEN Heard(f.eboot, f.tick) ELSE cHeard
  /\ LET acked == cPending.present /\ f.cboot = cBoot /\ f.lastId = cPending.id
     IN /\ cPending' = IF acked THEN None ELSE cPending
        /\ cResults' = IF acked
                       THEN cResults \cup {[boot |-> cBoot, id |-> cPending.id, result |-> "acked", at |-> now]}
                       ELSE cResults
  /\ UNCHANGED <<now, cBoot, cNext, edge, frames, ghosts>>

ControlIssue ==
  /\ RoomToSend
  /\ cNext <= MaxId
  /\ cHeard.present
  /\ cPending' = Pending(cNext, now, cHeard.boot)
  /\ cNext' = cNext + 1
  /\ issued' = issued \cup {[boot |-> cBoot, id |-> cNext]}
  /\ frames' = frames \cup {[type |-> "command", cboot |-> cBoot, eboot |-> cHeard.boot,
                             echo |-> cHeard.tick, id |-> cNext, sentAt |-> now]}
  /\ UNCHANGED <<now, cBoot, cHeard, cResults, edge, applied, aliveProof>>

ControlResend ==
  /\ RoomToSend
  /\ cPending.present
  /\ cHeard.present
  /\ cHeard.boot = cPending.eboot
  /\ cPending' = Pending(cPending.id, now, cPending.eboot)
  /\ frames' = frames \cup {[type |-> "command", cboot |-> cBoot, eboot |-> cHeard.boot,
                             echo |-> cHeard.tick, id |-> cPending.id, sentAt |-> now]}
  /\ UNCHANGED <<now, cBoot, cNext, cHeard, cResults, edge, ghosts>>

ControlHeartbeat ==
  /\ RoomToSend
  /\ cHeard.present
  /\ frames' = frames \cup {[type |-> "heartbeat", cboot |-> cBoot, eboot |-> cHeard.boot,
                             echo |-> cHeard.tick, id |-> 0, sentAt |-> now]}
  /\ UNCHANGED <<now, control, edge, ghosts>>

ControlGiveUp ==
  /\ cPending.present
  /\ now > cPending.sentAt + Fresh
  /\ cResults' = cResults \cup {[boot |-> cBoot, id |-> cPending.id, result |-> "noanswer", at |-> now]}
  /\ cPending' = None
  /\ UNCHANGED <<now, cBoot, cNext, cHeard, edge, frames, ghosts>>

ControlReboot ==
  /\ cBoot < MaxControlBoot
  /\ cBoot' = cBoot + 1
  /\ cNext' = 1
  /\ cPending' = None
  /\ cHeard' = None
  /\ UNCHANGED <<now, cResults, edge, frames, ghosts>>

EdgeReboot ==
  /\ eBoot < MaxEdgeBoot
  /\ eBoot' = eBoot + 1
  /\ eTick' = 0
  /\ eCtl' = 0
  /\ eAdopt' = 0
  /\ eLastId' = 0
  /\ eLastHeard' = None
  /\ UNCHANGED <<now, control, frames, ghosts>>

EdgeReceive(f) ==
  /\ f.type \in {"command", "heartbeat"}
  /\ LET fresh == f.eboot = eBoot /\ f.echo <= eTick /\ eTick - f.echo <= Fresh
         adopt == fresh /\ f.cboot # eCtl /\ (eCtl = 0 \/ f.echo > eAdopt)
         current == fresh /\ f.cboot = eCtl /\ f.echo >= eAdopt
         apply == current /\ f.type = "command" /\ f.id > eLastId
     IN /\ eCtl' = IF adopt THEN f.cboot ELSE eCtl
        /\ eAdopt' = IF adopt THEN eTick ELSE eAdopt
        /\ eLastId' = IF adopt THEN 0 ELSE IF apply THEN f.id ELSE eLastId
        /\ eLastHeard' = IF adopt THEN None ELSE IF current THEN Seen(eTick) ELSE eLastHeard
        /\ applied' = IF apply
                      THEN Append(applied, [boot |-> f.cboot, id |-> f.id, at |-> now, sentAt |-> f.sentAt])
                      ELSE applied
        /\ aliveProof' = IF current THEN f.sentAt ELSE aliveProof
  /\ UNCHANGED <<now, control, eBoot, eTick, frames, issued>>

Next ==
  \/ Tick
  \/ EdgeTelemetry
  \/ ControlIssue
  \/ ControlResend
  \/ ControlHeartbeat
  \/ ControlGiveUp
  \/ ControlReboot
  \/ EdgeReboot
  \/ \E f \in frames : ControlHear(f) \/ EdgeReceive(f)
  \/ (now = MaxTime /\ UNCHANGED vars)

Spec == Init /\ [][Next]_vars

EdgeAlive == eLastHeard.present /\ eTick - eLastHeard.tick <= Timeout

TypeOK ==
  /\ now \in 0..MaxTime
  /\ cBoot \in 1..MaxControlBoot
  /\ cNext \in 1..(MaxId + 1)
  /\ eBoot \in 1..MaxEdgeBoot
  /\ eTick \in 0..MaxTime
  /\ eCtl \in 0..MaxControlBoot
  /\ eAdopt \in 0..MaxTime
  /\ eLastId \in 0..MaxId
  /\ Len(applied) <= MaxId * MaxControlBoot

AtMostOnce ==
  \A i, j \in 1..Len(applied) :
    (i # j) => ~(applied[i].boot = applied[j].boot /\ applied[i].id = applied[j].id)

InOrder ==
  \A i, j \in 1..Len(applied) :
    (i < j /\ applied[i].boot = applied[j].boot) => applied[i].id < applied[j].id

OnlyIssued ==
  \A i \in 1..Len(applied) : [boot |-> applied[i].boot, id |-> applied[i].id] \in issued

FreshApply ==
  \A i \in 1..Len(applied) : applied[i].at - applied[i].sentAt <= Fresh

AckTruth ==
  \A r \in cResults :
    r.result = "acked" => \E i \in 1..Len(applied) : applied[i].boot = r.boot /\ applied[i].id = r.id

NoLateApply ==
  \A r \in cResults :
    r.result = "noanswer" =>
      \A i \in 1..Len(applied) :
        (applied[i].boot = r.boot /\ applied[i].id = r.id) => applied[i].at < r.at

AliveIsFresh == EdgeAlive => now - aliveProof <= Fresh + Timeout

TwoApplied == Len(applied) >= 2
GaveUp == \E r \in cResults : r.result = "noanswer"
Acked == \E r \in cResults : r.result = "acked"
AliveAfterControlReboot == EdgeAlive /\ cBoot > 1 /\ eCtl = cBoot
AppliedAfterEdgeReboot == eBoot > 1 /\ eLastId > 0
====
