import React from 'react';
import { Check, Flame, Lock, Unlock, Zap } from 'lucide-react';
import { PanelCard } from './ui/PanelCard';
import { MomentaryButton } from './ui/MomentaryButton';
import type { TelemetrySnapshot } from '../telemetry/telemetryTypes';

export interface EngineControlDeckProps {
  snapshot: TelemetrySnapshot;
  onToggleArm: () => void;
  onToggleIgnition: () => void;
  onStarterStart: () => void;
  onStarterStop: () => void;
  onSimKnobChange: (microseconds: number) => void;
  onEnableInputs: () => void;
}
function formatRunTime(seconds: number): string {
  const total = Math.floor(seconds);
  const mm = String(Math.floor(total / 60)).padStart(2, '0');
  const ss = String(total % 60).padStart(2, '0');
  return `${mm}:${ss}`;
}

export const EngineControlDeck: React.FC<EngineControlDeckProps> = ({
  snapshot,
  onToggleArm,
  onToggleIgnition,
  onStarterStart,
  onStarterStop,
  onSimKnobChange,
  onEnableInputs,
}) => {
  const { interlocks, stand } = snapshot;
  const rockerHoldsOff = stand !== null && stand.physicalControlsOn && !stand.rockerAtOn;
  const linkedHint = stand?.physicalControlsOn
    ? `Rocker at ${stand.rockerAtOn ? 'I' : 'O'}`
    : 'Physical controls off';
  const canArm = interlocks.edgeLinkOnline && interlocks.knobAtIdle && !interlocks.estopLatched;
  const canActuate = interlocks.armed && interlocks.edgeLinkOnline && !interlocks.estopLatched;
  const span = Math.max(1, snapshot.throttleMaxUs - snapshot.knobIdleUs);
  const handlePct = Math.round(((snapshot.knobUs - snapshot.knobIdleUs) / span) * 100);
  const isRunning =
    snapshot.enginePhase === 'RUNNING' ||
    snapshot.enginePhase === 'IDLE' ||
    snapshot.enginePhase === 'WOT';

  return (
    <PanelCard
      title="Engine Controls"
      testId="control-deck-card"
      badge={<span className="runtime-label num">Run {formatRunTime(snapshot.runTimeSeconds)}</span>}
    >
      <div className="simple-controls-layout">
        <div className="step-flow-rail" aria-hidden="true">
          <span className={interlocks.armed ? 'flow-seg seg-go' : 'flow-seg'} />
          <span className={interlocks.ignitionOn ? 'flow-seg seg-warn' : 'flow-seg'} />
          <span
            className={
              isRunning
                ? 'flow-seg seg-go'
                : interlocks.starterCranking
                ? 'flow-seg seg-accent'
                : 'flow-seg'
            }
          />
        </div>

        <div className="step-buttons-row">
          <button
            type="button"
            data-testid="arm-btn"
            disabled={stand !== null || (!interlocks.armed && !canArm)}
            className={interlocks.armed ? 'step-btn is-armed' : 'step-btn'}
            onClick={onToggleArm}
          >
            <span className={interlocks.armed ? 'led-bar led-go' : 'led-bar'} />
            <div className="step-head">
              <span className={interlocks.armed ? 'step-num is-done' : 'step-num'}>
                {interlocks.armed ? <Check size={14} /> : '1'}
              </span>
              {interlocks.armed ? <Unlock size={19} /> : <Lock size={19} />}
            </div>
            <div className="step-copy">
              <span className="step-title">
                {stand !== null
                  ? interlocks.armed
                    ? 'Linked'
                    : 'No Link'
                  : interlocks.armed
                  ? 'Unlocked'
                  : 'Unlock'}
              </span>
              <span className="step-hint">
                {stand !== null
                  ? linkedHint
                  : interlocks.armed
                  ? 'Tap to lock'
                  : !interlocks.knobAtIdle
                  ? 'Set to 0%'
                  : 'Ready'}
              </span>
            </div>
          </button>

          <button
            type="button"
            data-testid="ignition-btn"
            disabled={!canActuate || (rockerHoldsOff && !interlocks.ignitionOn)}
            className={interlocks.ignitionOn ? 'step-btn is-ign' : 'step-btn'}
            onClick={onToggleIgnition}
          >
            <span className={interlocks.ignitionOn ? 'led-bar led-warn' : 'led-bar'} />
            <div className="step-head">
              <span className={interlocks.ignitionOn ? 'step-num is-warn-done' : 'step-num'}>
                {interlocks.ignitionOn ? <Check size={14} /> : '2'}
              </span>
              <Flame size={19} />
            </div>
            <div className="step-copy">
              <span className="step-title">
                {interlocks.ignitionOn ? 'Ignition On' : 'Ignition Off'}
              </span>
              <span className="step-hint">
                {interlocks.ignitionOn
                  ? 'Tap to stop'
                  : rockerHoldsOff
                  ? 'Rocker to I first'
                  : stand !== null
                  ? 'Tap to switch on'
                  : 'Unlock first'}
              </span>
            </div>
          </button>

          <MomentaryButton
            active={interlocks.starterCranking}
            disabled={!canActuate}
            onPressStart={onStarterStart}
            onPressEnd={onStarterStop}
            className="step-btn step-starter"
            testId="starter-btn"
          >
            <span className={interlocks.starterCranking ? 'led-bar led-accent' : 'led-bar'} />
            <div className="step-head">
              <span className={isRunning ? 'step-num is-done' : 'step-num'}>
                {isRunning ? <Check size={14} /> : '3'}
              </span>
              <Zap size={19} />
            </div>
            <div className="step-copy">
              <span className="step-title">
                {interlocks.starterCranking ? 'Starting...' : isRunning ? 'Running' : 'Hold Start'}
              </span>
              <span className="step-hint">
                {isRunning
                  ? 'Engine active'
                  : stand?.starterLocked
                  ? 'Starter locked'
                  : stand !== null && !interlocks.ignitionOn
                  ? 'Ignition first'
                  : 'Hold to start'}
              </span>
            </div>
          </MomentaryButton>
        </div>

        <div className="handle-bar" data-testid="control-box-inputs">
          {stand !== null ? (
            <>
              <div className="handle-header">
                <span className="muted-label">Control Box Inputs</span>
                {!stand.physicalControlsOn ? (
                  <button
                    type="button"
                    className="inline-toggle"
                    onClick={onEnableInputs}
                    data-testid="enable-inputs-btn"
                  >
                    Enable Inputs
                  </button>
                ) : (
                  <span
                    className={
                      stand.knobStatus === 'none'
                        ? 'footer-val text-tone-danger'
                        : 'footer-val num'
                    }
                  >
                    {stand.knobStatus === 'none'
                      ? `Check knob wire (${stand.knobMv} mV)`
                      : `${handlePct}% · ${stand.knobMv} mV · ${
                          stand.knobArmed
                            ? 'Armed'
                            : stand.knobStatus === 'idle'
                            ? 'Idle'
                            : 'Turn to 0%'
                        }`}
                  </span>
                )}
              </div>
              {stand.physicalControlsOn && (
                <>
                  <div className="control-input-pills">
                    <span
                      className={
                        stand.rockerAtOn
                          ? 'control-input-chip is-warn'
                          : 'control-input-chip'
                      }
                      data-testid="rocker-state-chip"
                    >
                      Rocker: {stand.rockerAtOn ? 'I (ON)' : 'O (OFF)'}
                    </span>
                    <span
                      className={
                        stand.starterButtonDown
                          ? 'control-input-chip is-accent'
                          : 'control-input-chip'
                      }
                      data-testid="starter-btn-chip"
                    >
                      Start Btn: {stand.starterButtonDown ? 'HELD' : 'Up'}
                    </span>
                  </div>
                  <div className="control-knob-track" aria-hidden="true">
                    <div
                      className={
                        stand.knobStatus === 'none'
                          ? 'control-knob-fill is-danger'
                          : 'control-knob-fill'
                      }
                      style={{
                        width: `${
                          stand.knobStatus === 'none'
                            ? 100
                            : Math.max(0, Math.min(100, handlePct))
                        }%`,
                      }}
                    />
                  </div>
                </>
              )}
            </>
          ) : (
            <>
              <div className="handle-header">
                <span className="muted-label">Demo Handle</span>
                <span className="footer-val num">{handlePct}%</span>
              </div>
              <input
                type="range"
                className="tactical-slider"
                min={snapshot.knobIdleUs}
                max={snapshot.throttleMaxUs}
                step={5}
                value={snapshot.knobUs}
                onChange={(event) => onSimKnobChange(Number(event.target.value))}
                aria-label="Demo physical throttle handle"
                data-testid="sim-knob-slider"
              />
            </>
          )}
        </div>
      </div>
    </PanelCard>
  );
};
