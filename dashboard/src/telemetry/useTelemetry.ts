import { useCallback, useEffect, useRef, useState } from 'react';
import { espTelemetryBus } from './telemetryBus';
import { SimulatedEspTransport } from './simulatedTransport';
import {
  StandTransport,
  fetchSession,
  fetchSessions,
  standIsReachable,
  standViewToReplaySnapshot,
  stopStandNow,
  type LoadedSession,
} from './standTransport';
import type {
  CommandAck,
  SessionSummary,
  TelemetryCommand,
  TelemetryHistoryPoint,
  TelemetrySnapshot,
  TelemetrySource,
} from './telemetryTypes';

const HISTORY_LIMIT = 600;
const CSV_HEADER =
  'iso_time,source,phase,speed_kmh,speed_kt,rpm,raw_rpm,hall_rpm,temp_c,temp_fault,cdi_v,servo_v,throttle_pct,throttle_us,knob_us,fuel_state,fuel_g,fuel_pct,fuel_flow_g_min,fuel_flow_l_h,flow_state,flow_ml_min,fuel_used_ml,wind_kmh,wind_dir_deg,gps_fix,satellites,lat,lon,alt_m,hdg_deg,armed,ign_on,starter,estop';

function formatClock(timestampMs: number): string {
  return new Date(timestampMs).toTimeString().slice(0, 8);
}

function snapshotToHistoryPoint(next: TelemetrySnapshot): TelemetryHistoryPoint {
  return {
    timeLabel: formatClock(next.timestampMs),
    timestampMs: next.timestampMs,
    rpm: next.rpm,
    speedKmh: next.speedKmh,
    temperatureC: next.temperatureC,
    rawTemperatureC: next.rawTemperatureC ?? null,
    throttlePercent: next.throttlePercent,
    fuelPercent: next.fuelPercent,
    flowMlPerMin: next.fuelFlowSensorState === 'OK' ? next.fuelFlowSensorMlPerMin : null,
    fuelUsedMl: next.fuelFlowSensorState === 'OK' ? next.fuelUsedMillilitres : null,
    windSpeedKmh: next.windSpeedKmh,
  };
}

function snapshotToCsvRow(s: TelemetrySnapshot): string {
  return [
    new Date(s.timestampMs).toISOString(),
    s.source,
    s.enginePhase,
    s.speedKmh === null ? '' : s.speedKmh.toFixed(1),
    s.speedKnots === null ? '' : s.speedKnots.toFixed(1),
    Math.round(s.rpm),
    Math.round(s.rawRpm),
    Math.round(s.hallRpm),
    s.temperatureC === null ? '' : s.temperatureC.toFixed(2),
    s.temperatureFault,
    s.cdiVolts === null ? '' : s.cdiVolts.toFixed(2),
    s.servoVolts === null ? '' : s.servoVolts.toFixed(2),
    s.throttlePercent.toFixed(1),
    Math.round(s.throttleUs),
    Math.round(s.knobUs),
    s.fuelState,
    s.fuelGrams === null ? '' : s.fuelGrams,
    s.fuelPercent === null ? '' : s.fuelPercent.toFixed(1),
    s.fuelFlowGramsPerMinute === null ? '' : s.fuelFlowGramsPerMinute.toFixed(2),
    s.fuelFlowLitresPerHour === null ? '' : s.fuelFlowLitresPerHour.toFixed(3),
    s.fuelFlowSensorState,
    s.fuelFlowSensorMlPerMin === null ? '' : s.fuelFlowSensorMlPerMin,
    s.fuelUsedMillilitres === null ? '' : s.fuelUsedMillilitres,
    s.windSpeedKmh === null ? '' : s.windSpeedKmh.toFixed(1),
    s.windDirectionDegrees === null ? '' : Math.round(s.windDirectionDegrees),
    s.gps ? s.gps.fix : '',
    s.gps ? s.gps.satellites : '',
    s.gps ? s.gps.latitude.toFixed(6) : '',
    s.gps ? s.gps.longitude.toFixed(6) : '',
    s.gps ? s.gps.altitudeMeters.toFixed(1) : '',
    s.gps ? Math.round(s.gps.headingDegrees) : '',
    s.interlocks.armed ? 1 : 0,
    s.interlocks.ignitionOn ? 1 : 0,
    s.interlocks.starterCranking ? 1 : 0,
    s.interlocks.estopLatched ? 1 : 0,
  ].join(',');
}

export function useTelemetry() {
  const simTransportRef = useRef<SimulatedEspTransport | null>(null);
  const standTransportRef = useRef<StandTransport | null>(null);
  const sourceModeRef = useRef<TelemetrySource>('SIM');
  const pausedRef = useRef(false);
  const lastPacketPerfRef = useRef(performance.now());
  const csvRowsRef = useRef<string[]>([]);
  const recordingStartRef = useRef<number | null>(null);
  const replaySnapshotsRef = useRef<TelemetrySnapshot[]>([]);
  const replayHistoryRef = useRef<TelemetryHistoryPoint[]>([]);

  const [sourceMode, setSourceMode] = useState<TelemetrySource>('SIM');
  const [snapshot, setSnapshot] = useState<TelemetrySnapshot>(() =>
    espTelemetryBus.getSnapshot()
  );
  const [history, setHistory] = useState<TelemetryHistoryPoint[]>([]);
  const [chartPaused, setChartPaused] = useState(false);
  const [watchdogAgeMs, setWatchdogAgeMs] = useState(0);
  const [lastAck, setLastAck] = useState<CommandAck | null>(null);
  const [recording, setRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);

  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [loadedSession, setLoadedSession] = useState<LoadedSession | null>(null);
  const [replayIndex, setReplayIndex] = useState(0);
  const [replayPlaying, setReplayPlaying] = useState(false);
  const [replaySpeed, setReplaySpeed] = useState<number>(1);
  const [replayLoading, setReplayLoading] = useState(false);

  const applyReplayFrame = useCallback((idx: number) => {
    const snaps = replaySnapshotsRef.current;
    const hist = replayHistoryRef.current;
    if (snaps.length === 0) return;
    const clamped = Math.max(0, Math.min(snaps.length - 1, idx));
    setReplayIndex(clamped);
    setSnapshot(snaps[clamped]);
    setHistory(hist.slice(Math.max(0, clamped - HISTORY_LIMIT + 1), clamped + 1));
    lastPacketPerfRef.current = performance.now();
  }, []);

  const selectReplaySession = useCallback(
    async (sessionId: string) => {
      setReplayLoading(true);
      setReplayPlaying(false);
      const data = await fetchSession(sessionId);
      setReplayLoading(false);
      if (!data || data.frames.length === 0) {
        setLoadedSession(null);
        replaySnapshotsRef.current = [];
        replayHistoryRef.current = [];
        setLastAck({ accepted: false, reason: 'Session empty or unavailable' });
        return;
      }
      let peak = 0;
      const snaps: TelemetrySnapshot[] = [];
      const hist: TelemetryHistoryPoint[] = [];
      for (const frame of data.frames) {
        const snap = standViewToReplaySnapshot(frame, peak);
        peak = snap.peakRpm;
        snaps.push(snap);
        hist.push(snapshotToHistoryPoint(snap));
      }
      replaySnapshotsRef.current = snaps;
      replayHistoryRef.current = hist;
      setLoadedSession(data);
      setReplayIndex(0);
      setSnapshot(snaps[0]);
      setHistory(hist.slice(0, 1));
      lastPacketPerfRef.current = performance.now();
    },
    []
  );

  const refreshSessions = useCallback(async () => {
    const list = await fetchSessions();
    setSessions(list);
    return list;
  }, []);

  const switchSourceMode = useCallback(
    (nextMode: TelemetrySource) => {
      if (sourceModeRef.current === nextMode) return;
      sourceModeRef.current = nextMode;
      setSourceMode(nextMode);
      setReplayPlaying(false);

      if (nextMode === 'REPLAY') {
        simTransportRef.current?.stop();
        standTransportRef.current?.stop();
        setLastAck({ accepted: true, reason: 'Replay mode' });
        void refreshSessions().then((list) => {
          if (list.length > 0 && sourceModeRef.current === 'REPLAY') {
            void selectReplaySession(list[0].id);
          }
        });
        return;
      }

      const transport = nextMode === 'SIM' ? simTransportRef.current : standTransportRef.current;
      if (!transport) return;
      setHistory([]);
      espTelemetryBus.attachTransport(transport);
      setLastAck({
        accepted: true,
        reason: nextMode === 'SIM' ? 'Demo mode active' : 'Live stand',
      });
    },
    [refreshSessions, selectReplaySession]
  );

  useEffect(() => {
    if (sourceMode !== 'REPLAY' || !replayPlaying || !loadedSession) return;
    const frames = loadedSession.frames;
    if (replayIndex >= frames.length - 1) {
      setReplayPlaying(false);
      return;
    }
    const dtMs = Math.max(
      30,
      Math.min(1500, frames[replayIndex + 1].t_ms - frames[replayIndex].t_ms)
    );
    const delayMs = Math.max(25, Math.round(dtMs / replaySpeed));
    const timer = window.setTimeout(() => {
      applyReplayFrame(replayIndex + 1);
    }, delayMs);
    return () => window.clearTimeout(timer);
  }, [sourceMode, replayPlaying, loadedSession, replayIndex, replaySpeed, applyReplayFrame]);

  useEffect(() => {
    const sim = new SimulatedEspTransport();
    const stand = new StandTransport();
    simTransportRef.current = sim;
    standTransportRef.current = stand;
    let unmounted = false;

    espTelemetryBus.attachTransport(sim);
    void standIsReachable().then((reachable) => {
      if (reachable && !unmounted) {
        switchSourceMode('ESP32');
        void refreshSessions();
      }
    });

    const unsubscribe = espTelemetryBus.subscribe((next) => {
      if (sourceModeRef.current === 'REPLAY') return;
      lastPacketPerfRef.current = performance.now();
      setSnapshot(next);

      if (!pausedRef.current) {
        setHistory((prev) => {
          const point = snapshotToHistoryPoint(next);
          const trimmed =
            prev.length >= HISTORY_LIMIT ? prev.slice(prev.length - (HISTORY_LIMIT - 1)) : prev;
          return [...trimmed, point];
        });
      }

      if (recordingStartRef.current !== null) {
        csvRowsRef.current.push(snapshotToCsvRow(next));
        setRecordingSeconds(Math.floor((Date.now() - recordingStartRef.current) / 1000));
      }
    });

    const watchdogTimer = window.setInterval(() => {
      if (sourceModeRef.current === 'REPLAY') {
        setWatchdogAgeMs(0);
        return;
      }
      setWatchdogAgeMs(Math.round(performance.now() - lastPacketPerfRef.current));
    }, 150);

    return () => {
      unmounted = true;
      unsubscribe();
      window.clearInterval(watchdogTimer);
      sim.stop();
      stand.stop();
    };
  }, [switchSourceMode, refreshSessions]);

  const sendCommand = useCallback((command: TelemetryCommand): CommandAck => {
    if (command.type === 'ESTOP') {
      if (sourceModeRef.current !== 'ESP32') stopStandNow();
      if (sourceModeRef.current === 'REPLAY') {
        const ack = { accepted: true, reason: 'Stop sent to stand' };
        setLastAck(ack);
        return ack;
      }
    }
    if (sourceModeRef.current === 'REPLAY') {
      const ack = { accepted: false, reason: 'Switch to Live to control the stand' };
      setLastAck(ack);
      return ack;
    }
    const ack = espTelemetryBus.sendCommand(command);
    setLastAck(ack);
    return ack;
  }, []);

  const toggleChartPaused = useCallback(() => {
    setChartPaused((prev) => {
      pausedRef.current = !prev;
      return !prev;
    });
  }, []);

  const downloadCurrentCsv = useCallback(() => {
    const id = snapshot.stand?.session?.sessionId;
    if (!id) {
      setLastAck({ accepted: false, reason: 'No recorded session yet' });
      return;
    }
    const link = document.createElement('a');
    link.href = `/sessions/${encodeURIComponent(id)}.csv`;
    link.download = `${id}.csv`;
    link.click();
    setLastAck({ accepted: true, reason: `Exported ${id}.csv` });
  }, [snapshot]);

  const toggleRecording = useCallback(() => {
    if (sourceModeRef.current === 'ESP32') {
      const currentlyOn = snapshot.stand?.session?.enabled ?? snapshot.stand?.session?.recording ?? false;
      const ack = espTelemetryBus.sendCommand({ type: 'SET_RECORDING', on: !currentlyOn });
      setLastAck(ack);
      window.setTimeout(() => void refreshSessions(), 350);
      return;
    }

    if (recordingStartRef.current !== null) {
      const csvText = [CSV_HEADER, ...csvRowsRef.current].join('\n');
      const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
      const link = document.createElement('a');
      link.href = url;
      link.download = `drone-engine-${stamp}.csv`;
      link.click();
      URL.revokeObjectURL(url);

      recordingStartRef.current = null;
      csvRowsRef.current = [];
      setRecording(false);
      setRecordingSeconds(0);
      setLastAck({ accepted: true, reason: 'Log saved' });
    } else {
      csvRowsRef.current = [];
      recordingStartRef.current = Date.now();
      setRecording(true);
      setRecordingSeconds(0);
      setLastAck({ accepted: true, reason: 'Recording started' });
    }
  }, [snapshot, refreshSessions]);

  const resetStand = useCallback(() => {
    if (sourceModeRef.current === 'REPLAY') {
      setReplayPlaying(false);
      applyReplayFrame(0);
      setLastAck({ accepted: true, reason: 'Replay reset to start' });
      return;
    }
    setHistory([]);
    const ack = espTelemetryBus.sendCommand({ type: 'RESET_STAND' });
    setLastAck(ack);
    if (sourceModeRef.current === 'ESP32') {
      window.setTimeout(() => void refreshSessions(), 350);
    }
  }, [applyReplayFrame, refreshSessions]);
  const stepReplaySeconds = useCallback(
    (deltaSeconds: number) => {
      if (!loadedSession || loadedSession.frames.length === 0) return;
      const frames = loadedSession.frames;
      const targetMs = frames[replayIndex].t_ms + deltaSeconds * 1000;
      let best = replayIndex;
      if (deltaSeconds >= 0) {
        while (best < frames.length - 1 && frames[best].t_ms < targetMs) best += 1;
      } else {
        while (best > 0 && frames[best].t_ms > targetMs) best -= 1;
      }
      applyReplayFrame(best);
    },
    [loadedSession, replayIndex, applyReplayFrame]
  );

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        sendCommand({ type: 'ESTOP' });
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [sendCommand]);

  return {
    sourceMode,
    snapshot,
    history,
    chartPaused,
    watchdogAgeMs,
    lastAck,
    recording,
    recordingSeconds,
    sessions,
    loadedSession,
    replayIndex,
    replayPlaying,
    replaySpeed,
    replayLoading,
    switchSourceMode,
    sendCommand,
    resetStand,
    toggleChartPaused,
    toggleRecording,
    downloadCurrentCsv,
    refreshSessions,
    selectReplaySession,
    applyReplayFrame,
    setReplayPlaying,
    setReplaySpeed,
    stepReplaySeconds,
  };
}
