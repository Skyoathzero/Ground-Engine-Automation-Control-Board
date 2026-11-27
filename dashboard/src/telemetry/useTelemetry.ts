import { useCallback, useEffect, useRef, useState } from 'react';
import { espTelemetryBus } from './telemetryBus';
import { SimulatedEspTransport } from './simulatedTransport';
import { StandTransport, standIsReachable, stopStandNow } from './standTransport';
import type {
  CommandAck,
  TelemetryCommand,
  TelemetryHistoryPoint,
  TelemetrySnapshot,
  TelemetrySource,
} from './telemetryTypes';

const HISTORY_LIMIT = 90;
const CSV_HEADER =
  'iso_time,source,phase,speed_kmh,speed_kt,rpm,raw_rpm,hall_rpm,temp_c,temp_fault,cdi_v,servo_v,throttle_pct,throttle_us,knob_us,fuel_state,fuel_g,fuel_pct,fuel_flow_g_min,fuel_flow_l_h,flow_state,flow_ml_min,fuel_used_ml,wind_kmh,wind_dir_deg,gps_fix,satellites,lat,lon,alt_m,hdg_deg,armed,ign_on,starter,estop';

function formatClock(timestampMs: number): string {
  return new Date(timestampMs).toTimeString().slice(0, 8);
}

function snapshotToCsvRow(s: TelemetrySnapshot): string {
  return [
    new Date(s.timestampMs).toISOString(),
    s.source,
    s.enginePhase,
    s.speedKmh ?? '',
    s.speedKnots ?? '',
    s.rpm,
    s.rawRpm,
    s.hallRpm,
    s.temperatureC ?? '',
    s.temperatureFault,
    s.cdiVolts ?? '',
    s.servoVolts ?? '',
    s.throttlePercent,
    s.throttleUs,
    s.knobUs,
    s.fuelState,
    s.fuelGrams ?? '',
    s.fuelPercent ?? '',
    s.fuelFlowGramsPerMinute ?? '',
    s.fuelFlowLitresPerHour ?? '',
    s.fuelFlowSensorState,
    s.fuelFlowSensorMlPerMin ?? '',
    s.fuelUsedMillilitres ?? '',
    s.windSpeedKmh ?? '',
    s.windDirectionDegrees ?? '',
    s.gps?.fix ?? '',
    s.gps?.satellites ?? '',
    s.gps?.latitude ?? '',
    s.gps?.longitude ?? '',
    s.gps?.altitudeMeters ?? '',
    s.gps?.headingDegrees ?? '',
    s.interlocks.armed,
    s.interlocks.ignitionOn,
    s.interlocks.starterCranking,
    s.interlocks.estopLatched,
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

  const switchSourceMode = useCallback((nextMode: TelemetrySource) => {
    const transport = nextMode === 'SIM' ? simTransportRef.current : standTransportRef.current;
    if (!transport || sourceModeRef.current === nextMode) return;
    sourceModeRef.current = nextMode;
    setSourceMode(nextMode);
    setHistory([]);
    espTelemetryBus.attachTransport(transport);
    setLastAck({ accepted: true, reason: nextMode === 'SIM' ? 'Demo mode active' : 'Live stand' });
  }, []);

  useEffect(() => {
    const sim = new SimulatedEspTransport();
    const stand = new StandTransport();
    simTransportRef.current = sim;
    standTransportRef.current = stand;
    let unmounted = false;

    espTelemetryBus.attachTransport(sim);
    void standIsReachable().then((reachable) => {
      if (reachable && !unmounted) switchSourceMode('ESP32');
    });

    const unsubscribe = espTelemetryBus.subscribe((next) => {
      lastPacketPerfRef.current = performance.now();
      setSnapshot(next);

      if (!pausedRef.current) {
        setHistory((prev) => {
          const point: TelemetryHistoryPoint = {
            timeLabel: formatClock(next.timestampMs),
            timestampMs: next.timestampMs,
            rpm: next.rpm,
            speedKmh: next.speedKmh,
            temperatureC: next.temperatureC,
            throttlePercent: next.throttlePercent,
            fuelPercent: next.fuelPercent,
            windSpeedKmh: next.windSpeedKmh,
          };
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
      setWatchdogAgeMs(Math.round(performance.now() - lastPacketPerfRef.current));
    }, 150);

    return () => {
      unmounted = true;
      unsubscribe();
      window.clearInterval(watchdogTimer);
      sim.stop();
      stand.stop();
    };
  }, [switchSourceMode]);

  const sendCommand = useCallback((command: TelemetryCommand): CommandAck => {
    if (command.type === 'ESTOP' && sourceModeRef.current === 'SIM') stopStandNow();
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

  const toggleRecording = useCallback(() => {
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
  }, []);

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
    switchSourceMode,
    sendCommand,
    toggleChartPaused,
    toggleRecording,
  };
}
