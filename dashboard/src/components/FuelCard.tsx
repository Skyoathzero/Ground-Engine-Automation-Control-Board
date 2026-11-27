import React from 'react';
import { PanelCard } from './ui/PanelCard';
import { NotFitted } from './ui/NotFitted';
import { StatusPill, type PillTone } from './ui/StatusPill';
import { DEFAULT_THRESHOLDS, type TelemetrySnapshot } from '../telemetry/telemetryTypes';

export interface FuelCardProps {
  snapshot: TelemetrySnapshot;
}

function getFuelStatus(percent: number): { label: string; tone: PillTone } {
  if (percent <= DEFAULT_THRESHOLDS.fuelCritPercent) {
    return { label: 'Critical', tone: 'danger' };
  }
  if (percent <= DEFAULT_THRESHOLDS.fuelLowPercent) {
    return { label: 'Low', tone: 'warn' };
  }
  return { label: 'Good', tone: 'go' };
}

function formatFlow(litresPerHour: number | null, gramsPerMinute: number | null): string {
  if (litresPerHour === null || gramsPerMinute === null) {
    return 'Flow —';
  }
  return `${litresPerHour.toFixed(2)} L/h · ${gramsPerMinute.toFixed(1)} g/min`;
}

export const FuelCard: React.FC<FuelCardProps> = ({ snapshot }) => {
  const { fuelState, fuelGrams, fuelPercent, fuelFlowLitresPerHour, fuelFlowGramsPerMinute } =
    snapshot;

  if (fuelState === 'OFF') {
    return <NotFitted title="Fuel" sensor="fuel level" testId="fuel-card" />;
  }

  const flowLabel = formatFlow(fuelFlowLitresPerHour, fuelFlowGramsPerMinute);

  if (fuelState === 'NO_READING' || fuelState === 'UNCALIBRATED') {
    const label = fuelState === 'NO_READING' ? 'No Reading' : 'Uncalibrated';
    const note = fuelState === 'NO_READING' ? 'Scale not answering' : 'Calibration needed';
    return (
      <PanelCard
        title="Fuel"
        testId="fuel-card"
        className="card-aura-warn"
        badge={<StatusPill label={label} tone="warn" dot />}
      >
        <div className="fuel-sight-layout">
          <div className="fuel-readout-col">
            <div className="compact-hero-row">
              <span className="compact-number num text-tone-warn" data-testid="fuel-grams">
                --
              </span>
              <span className="compact-unit">g</span>
            </div>
            <span className="muted-label">{note}</span>
            <span className="fuel-meta-line num">{flowLabel}</span>
          </div>
        </div>
      </PanelCard>
    );
  }

  const gramsText = fuelGrams !== null ? `${fuelGrams} g` : '-- g';

  if (fuelPercent === null) {
    return (
      <PanelCard
        title="Fuel"
        testId="fuel-card"
        badge={<StatusPill label="OK" tone="go" dot />}
      >
        <div className="fuel-sight-layout">
          <div className="fuel-readout-col">
            <div className="compact-hero-row">
              <span className="compact-number num text-tone-go" data-testid="fuel-grams">
                {fuelGrams !== null ? fuelGrams : '--'}
              </span>
              <span className="compact-unit">g</span>
            </div>
            <span className="muted-label">full mark not set</span>
            <span className="fuel-meta-line num">{flowLabel}</span>
          </div>
        </div>
      </PanelCard>
    );
  }

  const fuel = Math.max(0, Math.min(100, fuelPercent));
  const status = getFuelStatus(fuel);

  return (
    <PanelCard
      title="Fuel"
      testId="fuel-card"
      badge={<StatusPill label={status.label} tone={status.tone} dot />}
    >
      <div className="fuel-sight-layout">
        <div className="fuel-readout-col">
          <div className="compact-hero-row">
            <span
              className={`compact-number num text-tone-${status.tone}`}
              data-testid="fuel-pct"
            >
              {fuel.toFixed(0)}
            </span>
            <span className="compact-unit">%</span>
          </div>
          <span className="muted-label num" data-testid="fuel-grams">
            {gramsText}
          </span>
          <span className="fuel-meta-line num">{flowLabel}</span>
        </div>

        <div className="sight-assembly">
          <div className="sight-scale" aria-hidden="true">
            <span>F</span>
            <span>½</span>
            <span>E</span>
          </div>
          <div className="sight-glass" aria-label={`Fuel tank ${fuel.toFixed(0)} percent`}>
            <div
              className={`sight-liquid liquid-${status.tone}`}
              style={{ height: `${fuel}%` }}
            >
              <span className="sight-meniscus" />
            </div>
            <span className="sight-mark" style={{ bottom: '75%' }} />
            <span className="sight-mark" style={{ bottom: '50%' }} />
            <span className="sight-mark sight-mark-low" style={{ bottom: '25%' }} />
          </div>
        </div>
      </div>
    </PanelCard>
  );
};
