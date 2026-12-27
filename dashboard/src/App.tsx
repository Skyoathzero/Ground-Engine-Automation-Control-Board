import { useState } from 'react';
import { useTelemetry } from './telemetry/useTelemetry';
import { CommandHeader } from './components/CommandHeader';
import { RpmGaugeCard } from './components/RpmGaugeCard';
import { SpeedCard } from './components/SpeedCard';
import { TemperatureCard } from './components/TemperatureCard';
import { PowerCard } from './components/PowerCard';
import { ThrottleCard } from './components/ThrottleCard';
import { FuelCard } from './components/FuelCard';
import { WindCard } from './components/WindCard';
import { GpsStatusCard } from './components/GpsStatusCard';
import { TelemetryTrendChart } from './components/TelemetryTrendChart';
import { EngineControlDeck } from './components/EngineControlDeck';
import { ReplayBar } from './components/ReplayBar';
export function App() {
  const [daylightMode, setDaylightMode] = useState(false);

  const {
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
  } = useTelemetry();
  const ambientTone = snapshot.interlocks.estopLatched
    ? 'ambient-danger'
    : snapshot.enginePhase === 'WOT'
    ? 'ambient-warn'
    : snapshot.enginePhase === 'RUNNING' || snapshot.enginePhase === 'IDLE'
    ? 'ambient-running'
    : '';

  const rootClass = [
    'gcs-screen',
    ambientTone,
    daylightMode ? 'theme-daylight' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={rootClass} data-testid="gcs-root">
      <CommandHeader
        snapshot={snapshot}
        sourceMode={sourceMode}
        watchdogAgeMs={watchdogAgeMs}
        recording={recording}
        recordingSeconds={recordingSeconds}
        lastAck={lastAck}
        daylightMode={daylightMode}
        onToggleDaylight={() => setDaylightMode((v) => !v)}
        onSwitchSource={switchSourceMode}
        onToggleRecord={toggleRecording}
        onDownloadCsv={downloadCurrentCsv}
        onResetStand={resetStand}
        onEstop={() => sendCommand({ type: 'ESTOP' })}
        onClearEstop={() => sendCommand({ type: 'CLEAR_ESTOP' })}
        onEnableOutputs={() => sendCommand({ type: 'ENABLE_OUTPUTS' })}
      />
      {sourceMode === 'REPLAY' && (
        <ReplayBar
          sessions={sessions}
          loadedSession={loadedSession}
          replayIndex={replayIndex}
          playing={replayPlaying}
          speed={replaySpeed}
          loading={replayLoading}
          onRefresh={() => void refreshSessions()}
          onSelectSession={(id) => void selectReplaySession(id)}
          onSeek={(idx) => {
            setReplayPlaying(false);
            applyReplayFrame(idx);
          }}
          onTogglePlay={() => {
            if (loadedSession && replayIndex >= loadedSession.frames.length - 1) {
              applyReplayFrame(0);
            }
            setReplayPlaying((p) => !p);
          }}
          onSetSpeed={setReplaySpeed}
          onStepSeconds={(delta) => {
            setReplayPlaying(false);
            stepReplaySeconds(delta);
          }}
        />
      )}

      <main className="gcs-grid">
        <section className="telemetry-row">
          <RpmGaugeCard
            snapshot={snapshot}
            onResetPeak={
              sourceMode === 'REPLAY' ? undefined : () => sendCommand({ type: 'RESET_PEAK_RPM' })
            }
          />
          <FuelCard snapshot={snapshot} />
          <TemperatureCard snapshot={snapshot} />
          <PowerCard snapshot={snapshot} />
          <ThrottleCard
            snapshot={snapshot}
            onSetAuthority={(authority) =>
              sendCommand({ type: 'SET_THROTTLE_AUTHORITY', authority })
            }
            onSetThrottleUs={(microseconds) =>
              sendCommand({ type: 'SET_THROTTLE_US', microseconds })
            }
          />
        </section>

        <section className="operations-row">
          <TelemetryTrendChart
            history={history}
            paused={chartPaused}
            onTogglePause={toggleChartPaused}
          />

          <div className="middle-stack">
            <div className="env-pair-row">
              <WindCard snapshot={snapshot} />
              <SpeedCard snapshot={snapshot} />
            </div>
            <GpsStatusCard snapshot={snapshot} />
          </div>
          <EngineControlDeck
            snapshot={snapshot}
            onToggleArm={() =>
              sendCommand({ type: 'SET_ARMED', armed: !snapshot.interlocks.armed })
            }
            onToggleIgnition={() =>
              sendCommand({
                type: 'SET_IGNITION',
                on: !snapshot.interlocks.ignitionOn,
              })
            }
            onStarterStart={() => sendCommand({ type: 'SET_STARTER', active: true })}
            onStarterStop={() => sendCommand({ type: 'SET_STARTER', active: false })}
            onSimKnobChange={(microseconds) =>
              sendCommand({ type: 'SET_SIM_KNOB_US', microseconds })
            }
            onEnableInputs={() => sendCommand({ type: 'ENABLE_INPUTS' })}
          />
        </section>
      </main>
    </div>
  );
}

export default App;
