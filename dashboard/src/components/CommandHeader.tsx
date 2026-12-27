import React, { useEffect, useState } from 'react';
import { Circle, Download, Moon, OctagonAlert, RotateCcw, Square, Sun } from 'lucide-react';
import {
  DEFAULT_THRESHOLDS,
  type CommandAck,
  type StandStatus,
  type TelemetrySnapshot,
  type TelemetrySource,
} from '../telemetry/telemetryTypes';

export interface CommandHeaderProps {
  snapshot: TelemetrySnapshot;
  sourceMode: TelemetrySource;
  watchdogAgeMs: number;
  recording: boolean;
  recordingSeconds: number;
  lastAck: CommandAck | null;
  daylightMode: boolean;
  onToggleDaylight: () => void;
  onSwitchSource: (source: TelemetrySource) => void;
  onToggleRecord: () => void;
  onDownloadCsv: () => void;
  onResetStand: () => void;
  onEstop: () => void;
  onClearEstop: () => void;
  onEnableOutputs: () => void;
}
function standTrouble(stand: StandStatus | null): { label: string; tone: 'warn' | 'danger' } | null {
  if (stand === null) return null;
  switch (stand.link) {
    case 'PANEL_STOPPED':
      return { label: 'Stand Program Not Running', tone: 'danger' };
    case 'BOARD_UNPLUGGED':
      return { label: 'Control Board Unplugged', tone: 'danger' };
    case 'BOARD_SILENT':
      return { label: 'Control Board Silent', tone: 'danger' };
    case 'EDGE_SILENT':
      return stand.edgeHeard
        ? { label: 'Engine Board Not Answering', tone: 'danger' }
        : { label: 'Control Ready · Waiting for Edge', tone: 'warn' };
    case 'OK':
      return null;
  }
}
function standNotes(stand: StandStatus | null): string[] {
  if (stand === null || stand.link !== 'OK') return [];
  const notes: string[] = [];
  if (stand.notice) notes.push(stand.notice);
  if (stand.starterLocked) notes.push('Starter locked: cut the engine board power to reset');
  if (stand.throttleLatched) notes.push('Throttle latched: bring it to idle');
  if (!stand.rpmProtectionOn) notes.push('RPM protection off');
  return notes;
}

function formatDuration(totalSeconds: number): string {
  const whole = Math.max(0, Math.floor(totalSeconds));
  const mins = String(Math.floor(whole / 60)).padStart(2, '0');
  const secs = String(whole % 60).padStart(2, '0');
  return `${mins}:${secs}`;
}

function getOverallStatus(
  snapshot: TelemetrySnapshot,
  watchdogStale: boolean
): { label: string; tone: 'go' | 'warn' | 'danger' | 'neutral' } {
  if (snapshot.source === 'REPLAY') {
    return { label: 'Session Replay', tone: 'neutral' };
  }
  if (snapshot.interlocks.estopLatched) {
    return { label: 'Emergency Stopped', tone: 'danger' };
  }
  const trouble = standTrouble(snapshot.stand);
  if (trouble !== null) {
    return trouble;
  }
  if (watchdogStale || !snapshot.interlocks.edgeLinkOnline) {
    return { label: 'Signal Lost', tone: 'danger' };
  }
  if (
    snapshot.temperatureFault === 'OVERHEAT' ||
    snapshot.temperatureFault === 'UNSTABLE' ||
    snapshot.temperatureFault === 'INVALID_READING' ||
    (snapshot.temperatureC === null && (snapshot.interlocks.ignitionOn || snapshot.rpm > 0 ||
      (snapshot.rawTemperatureC ?? 0) >= DEFAULT_THRESHOLDS.tempWarnC)) ||
    snapshot.temperatureFault === 'OPEN_PROBE' ||
    snapshot.temperatureFault === 'REVERSED_POLARITY'
  ) {
    return { label: 'Temp Warning', tone: 'danger' };
  }
  if (snapshot.fuelPercent !== null && snapshot.fuelPercent <= DEFAULT_THRESHOLDS.fuelCritPercent) {
    return { label: 'Fuel Critical', tone: 'danger' };
  }
  if (snapshot.windSpeedKmh !== null && snapshot.windSpeedKmh >= DEFAULT_THRESHOLDS.windHighKmh) {
    return { label: 'High Wind Warning', tone: 'danger' };
  }
  if (
    snapshot.enginePhase === 'RUNNING' ||
    snapshot.enginePhase === 'IDLE' ||
    snapshot.enginePhase === 'WOT'
  ) {
    return { label: 'Engine Running', tone: 'go' };
  }
  if (snapshot.enginePhase === 'CRANKING') {
    return { label: 'Starter Cranking', tone: 'warn' };
  }
  if (snapshot.enginePhase === 'TURNING') {
    return { label: 'Engine Turning', tone: 'warn' };
  }
  if (snapshot.stand !== null) {
    return snapshot.interlocks.ignitionOn
      ? { label: 'Ignition On', tone: 'warn' }
      : { label: 'Standby', tone: 'go' };
  }
  if (snapshot.interlocks.armed) {
    return { label: 'Ready to Start', tone: 'warn' };
  }
  return { label: 'Standby', tone: 'go' };
}

export const CommandHeader: React.FC<CommandHeaderProps> = ({
  snapshot,
  sourceMode,
  watchdogAgeMs,
  recording,
  recordingSeconds,
  lastAck,
  daylightMode,
  onToggleDaylight,
  onSwitchSource,
  onToggleRecord,
  onDownloadCsv,
  onResetStand,
  onEstop,
  onClearEstop,
  onEnableOutputs,
}) => {
  const [clock, setClock] = useState(() => new Date().toTimeString().slice(0, 8));

  useEffect(() => {
    const id = window.setInterval(() => {
      setClock(new Date().toTimeString().slice(0, 8));
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const watchdogStale = watchdogAgeMs > DEFAULT_THRESHOLDS.watchdogLimitMs;
  const overall = getOverallStatus(snapshot, watchdogStale);
  const notes = standNotes(snapshot.stand);
  const outputsOff = snapshot.stand?.link === 'OK' && !snapshot.stand.outputsEnabled;
  const rotorSpinDuration =
    snapshot.rpm > 120 ? Math.max(0.14, 1.4 - (snapshot.rpm / 9000) * 1.2) : 0;

  return (
    <header className="command-header" data-testid="command-header">
      <div className="header-group">
        <div className="brand-lockup">
          <div
            className={snapshot.rpm > 120 ? 'brand-mark is-spinning' : 'brand-mark'}
            aria-hidden="true"
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
              <path
                d="M5.5 5.5L18.5 18.5M18.5 5.5L5.5 18.5"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                opacity="0.55"
              />
              <rect x="9.5" y="9.5" width="5" height="5" rx="1.4" fill="currentColor" />
              {[
                { cx: 5.5, cy: 5.5 },
                { cx: 18.5, cy: 5.5 },
                { cx: 5.5, cy: 18.5 },
                { cx: 18.5, cy: 18.5 },
              ].map((rotor, idx) => (
                <g
                  key={idx}
                  style={
                    rotorSpinDuration > 0
                      ? {
                          transformOrigin: `${rotor.cx}px ${rotor.cy}px`,
                          animation: `rotorSpin ${rotorSpinDuration}s linear infinite`,
                        }
                      : undefined
                  }
                >
                  <circle
                    cx={rotor.cx}
                    cy={rotor.cy}
                    r="3.2"
                    stroke="currentColor"
                    strokeWidth="1.3"
                    strokeDasharray="3 2.2"
                  />
                  <circle cx={rotor.cx} cy={rotor.cy} r="1" fill="currentColor" />
                </g>
              ))}
            </svg>
          </div>
          <div className="brand-text">
            <span className="app-title">Drone Engine Monitor</span>
            <span className="header-clock num">{clock}</span>
          </div>
        </div>

        <div className="source-switch" role="group" aria-label="Mode">
          <button
            type="button"
            className={sourceMode === 'SIM' ? 'source-btn active' : 'source-btn'}
            onClick={() => onSwitchSource('SIM')}
          >
            Demo
          </button>
          <button
            type="button"
            className={sourceMode === 'ESP32' ? 'source-btn active' : 'source-btn'}
            onClick={() => onSwitchSource('ESP32')}
          >
            Live
          </button>
          <button
            type="button"
            className={sourceMode === 'REPLAY' ? 'source-btn active' : 'source-btn'}
            onClick={() => onSwitchSource('REPLAY')}
          >
            Replay
          </button>
        </div>
        <div className={`overall-status status-${overall.tone}`} data-testid="watchdog-status">
          <span className={`dot dot-${overall.tone}`} />
          <span>{overall.label}</span>
        </div>
      </div>

      <div className="header-group">
        {lastAck && !lastAck.accepted && (
          <span className="ack-notice" data-testid="command-ack">
            {lastAck.reason}
          </span>
        )}
        {notes.map((note) => (
          <span key={note} className="ack-notice" data-testid="stand-note">
            {note}
          </span>
        ))}
        {outputsOff && (
          <button
            type="button"
            className="reset-estop-btn"
            onClick={onEnableOutputs}
            title="Lets the engine board drive its relays and servo. No relay should click."
            data-testid="enable-outputs-btn"
          >
            <span>Enable Outputs</span>
          </button>
        )}

        <button
          type="button"
          className="theme-toggle-btn"
          onClick={onToggleDaylight}
          title={daylightMode ? 'Switch to dark mode' : 'Switch to bright outdoor mode'}
          aria-label={daylightMode ? 'Switch to dark mode' : 'Switch to bright outdoor mode'}
        >
          {daylightMode ? <Moon size={18} /> : <Sun size={18} />}
        </button>

        <button
          type="button"
          className={
            recording || (sourceMode === 'ESP32' && (snapshot.stand?.session?.enabled ?? snapshot.stand?.session?.recording))
              ? 'rec-btn is-recording'
              : 'rec-btn'
          }
          onClick={onToggleRecord}
          title={
            sourceMode === 'ESP32'
              ? (snapshot.stand?.session?.enabled ?? snapshot.stand?.session?.recording)
                ? 'Stop and save current recording'
                : 'Start a new recording session'
              : 'Start or stop Demo CSV recording'
          }
          data-testid="record-csv-btn"
        >
          {recording || (sourceMode === 'ESP32' && (snapshot.stand?.session?.enabled ?? snapshot.stand?.session?.recording)) ? (
            <Square size={13} />
          ) : (
            <Circle size={13} />
          )}
          <span className="num">
            {sourceMode === 'ESP32'
              ? (snapshot.stand?.session?.enabled ?? snapshot.stand?.session?.recording)
                ? `Stop Rec ${formatDuration(snapshot.stand?.session?.durationSeconds ?? 0)}`
                : 'Start Rec'
              : recording
              ? `Stop Rec ${formatDuration(recordingSeconds)}`
              : 'Start Rec'}
          </span>
        </button>
        {sourceMode === 'ESP32' && snapshot.stand?.session?.sessionId && (
          <button
            type="button"
            className="reset-estop-btn"
            onClick={onDownloadCsv}
            title="Download latest recorded session as CSV"
            data-testid="download-csv-btn"
          >
            <Download size={15} />
            <span>CSV</span>
          </button>
        )}
        <button
          type="button"
          className="reset-estop-btn"
          onClick={sourceMode === 'SIM' && snapshot.interlocks.estopLatched ? onClearEstop : onResetStand}
          title="Reset to initial state (STOP, zero timer & chart, fresh check)"
          data-testid="reset-stand-btn"
        >
          <RotateCcw size={15} />
          <span>Reset</span>
        </button>
        <button
          type="button"
          className={snapshot.interlocks.estopLatched ? 'estop-trigger latched' : 'estop-trigger'}
          onClick={onEstop}
          data-testid="estop-btn"
        >
          <OctagonAlert size={19} />
          <span>EMERGENCY STOP</span>
        </button>
      </div>
    </header>
  );
};
