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

function formatScaleFlow(litresPerHour: number | null, gramsPerMinute: number | null): string {
  if (litresPerHour === null || gramsPerMinute === null) {
    return 'Flow —';
  }
  return `${litresPerHour.toFixed(2)} L/h · ${gramsPerMinute.toFixed(1)} g/min`;
}

function renderSightGlass(percent: number, tone: PillTone) {
  return (
    <div className="sight-assembly">
      <div className="sight-scale" aria-hidden="true">
        <span>F</span>
        <span>½</span>
        <span>E</span>
      </div>
      <div className="sight-glass" aria-label={`Fuel tank ${percent.toFixed(0)} percent`}>
        <div className={`sight-liquid liquid-${tone}`} style={{ height: `${percent}%` }}>
          <span className="sight-meniscus" />
        </div>
        <span className="sight-mark" style={{ bottom: '75%' }} />
        <span className="sight-mark" style={{ bottom: '50%' }} />
        <span className="sight-mark sight-mark-low" style={{ bottom: '25%' }} />
      </div>
    </div>
  );
}

export const FuelCard: React.FC<FuelCardProps> = ({ snapshot }) => {
  const {
    fuelState,
    fuelGrams,
    fuelPercent,
    fuelFlowLitresPerHour,
    fuelFlowGramsPerMinute,
    fuelFlowSensorState,
    fuelFlowSensorMlPerMin,
    fuelUsedMillilitres,
  } = snapshot;

  if (fuelState === 'OFF' && fuelFlowSensorState === 'OFF') {
    return <NotFitted title="Fuel" sensor="fuel level" testId="fuel-card" />;
  }

  const gramsText = fuelGrams !== null ? `${fuelGrams} g` : '-- g';

  if (fuelFlowSensorState === 'OK') {
    const sensorLph =
      fuelFlowSensorMlPerMin !== null
        ? (fuelFlowSensorMlPerMin * 60) / 1000
        : fuelFlowLitresPerHour;
    const scaleFuel =
      fuelState === 'OK' && fuelPercent !== null ? Math.max(0, Math.min(100, fuelPercent)) : null;
    const scaleStatus = scaleFuel !== null ? getFuelStatus(scaleFuel) : null;
    const flowing = (fuelFlowSensorMlPerMin ?? 0) > 0;

    let badgeLabel = flowing ? 'Flowing' : 'Ready';
    let badgeTone: PillTone = flowing ? 'go' : 'accent';
    let cardClass: string | undefined;
    if (scaleStatus !== null) {
      badgeLabel = scaleStatus.label;
      badgeTone = scaleStatus.tone;
      if (scaleStatus.tone === 'danger') cardClass = 'card-aura-danger';
      else if (scaleStatus.tone === 'warn') cardClass = 'card-aura-warn';
    }

    return (
      <PanelCard
        title="Fuel Flow"
        testId="fuel-card"
        className={cardClass}
        badge={<StatusPill label={badgeLabel} tone={badgeTone} dot />}
      >
        <div className="simple-metric-body">
          <div className="big-value-group">
            <span
              className={`big-number num ${flowing ? 'text-tone-go' : ''}`}
              data-testid="fuel-flow-ml-min"
            >
              {fuelFlowSensorMlPerMin !== null ? fuelFlowSensorMlPerMin : '--'}
            </span>
            <span className="big-unit">mL/min</span>
          </div>

          <div className="fuel-stats-strip">
            <div className="fuel-stat-box">
              <span className="muted-label">Total Used</span>
              <span className="fuel-stat-val num" data-testid="fuel-used-ml">
                {fuelUsedMillilitres !== null ? `${fuelUsedMillilitres} mL` : '-- mL'}
              </span>
            </div>
            <div className="fuel-stat-box">
              <span className="muted-label">Rate</span>
              <span className="fuel-stat-val num" data-testid="fuel-flow-lph">
                {sensorLph !== null ? `${sensorLph.toFixed(2)} L/h` : '-- L/h'}
              </span>
            </div>
          </div>

          <div className="card-footer-line">
            <span className="muted-label">
              {scaleFuel !== null ? 'Tank Scale' : 'Flow Sensor'}
            </span>
            <span className="footer-val num" data-testid="fuel-grams">
              {scaleFuel !== null ? (
                <>
                  {gramsText} · <span data-testid="fuel-pct">{scaleFuel.toFixed(0)}%</span>
                </>
              ) : fuelState === 'OK' ? (
                gramsText
              ) : (
                'OF05ZAT · GPIO15'
              )}
            </span>
          </div>
        </div>
      </PanelCard>
    );
  }

  if (fuelFlowSensorState === 'UNCALIBRATED') {
    if (fuelState === 'OFF') {
      return (
        <PanelCard
          title="Fuel"
          testId="fuel-card"
          className="card-aura-warn"
          badge={<StatusPill label="Flow not calibrated" tone="warn" dot />}
        >
          <div className="fuel-sight-layout">
            <div className="fuel-readout-col">
              <div className="compact-hero-row">
                <span className="compact-number num text-tone-warn" data-testid="fuel-flow-lph">
                  --
                </span>
                <span className="compact-unit">L/h</span>
              </div>
              <span className="muted-label">Calibration needed</span>
            </div>
          </div>
        </PanelCard>
      );
    }

    if (fuelState === 'NO_READING' || fuelState === 'UNCALIBRATED') {
      const note =
        fuelState === 'NO_READING' ? 'Scale not answering' : 'Scale calibration needed';
      return (
        <PanelCard
          title="Fuel"
          testId="fuel-card"
          className="card-aura-warn"
          badge={<StatusPill label="Flow not calibrated" tone="warn" dot />}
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
              <span className="fuel-meta-line">Flow not calibrated</span>
            </div>
          </div>
        </PanelCard>
      );
    }

    if (fuelPercent === null) {
      return (
        <PanelCard
          title="Fuel"
          testId="fuel-card"
          className="card-aura-warn"
          badge={<StatusPill label="Flow not calibrated" tone="warn" dot />}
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
              <span className="fuel-meta-line">Flow not calibrated</span>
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
        className="card-aura-warn"
        badge={<StatusPill label="Flow not calibrated" tone="warn" dot />}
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
            <span className="fuel-meta-line">Flow not calibrated</span>
          </div>
          {renderSightGlass(fuel, status.tone)}
        </div>
      </PanelCard>
    );
  }

  const flowLabel = formatScaleFlow(fuelFlowLitresPerHour, fuelFlowGramsPerMinute);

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
        {renderSightGlass(fuel, status.tone)}
      </div>
    </PanelCard>
  );
};
