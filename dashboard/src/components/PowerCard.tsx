import React from 'react';
import { PanelCard } from './ui/PanelCard';
import { NotFitted } from './ui/NotFitted';
import { StatusPill, type PillTone } from './ui/StatusPill';
import type { TelemetrySnapshot } from '../telemetry/telemetryTypes';

export interface PowerCardProps {
  snapshot: TelemetrySnapshot;
}

interface RailRowProps {
  label: string;
  volts: number | null;
  overRange: boolean;
  lowest10s: number | null;
  testId: string;
}

const RailRow: React.FC<RailRowProps> = ({ label, volts, overRange, lowest10s, testId }) => (
  <div className="power-rail-row">
    <div className="power-rail-head">
      <span className="muted-label">{label}</span>
      {lowest10s !== null ? (
        <span className="power-low-tag num">10 s low {lowest10s.toFixed(2)} V</span>
      ) : overRange ? (
        <span className="power-low-tag text-tone-danger">Over range</span>
      ) : (
        <span className="power-low-tag">Off</span>
      )}
    </div>
    <div className="compact-hero-row">
      {overRange ? (
        <span className="power-over-label text-tone-danger" data-testid={testId}>
          Over range
        </span>
      ) : volts === null ? (
        <span className="power-value-off num" data-testid={testId}>
          --
        </span>
      ) : (
        <>
          <span className="power-number num" data-testid={testId}>
            {volts.toFixed(2)}
          </span>
          <span className="compact-unit">V</span>
        </>
      )}
    </div>
  </div>
);

export const PowerCard: React.FC<PowerCardProps> = ({ snapshot }) => {
  const {
    cdiVolts,
    cdiVoltsOverRange,
    cdiVoltsLowest10s,
    servoVolts,
    servoVoltsOverRange,
    servoVoltsLowest10s,
  } = snapshot;

  const cdiOff = cdiVolts === null && !cdiVoltsOverRange;
  const servoOff = servoVolts === null && !servoVoltsOverRange;
  if (cdiOff && servoOff) {
    return <NotFitted title="Power" sensor="voltage" testId="power-card" />;
  }

  const anyOverRange = cdiVoltsOverRange || servoVoltsOverRange;
  const badge: { label: string; tone: PillTone } = anyOverRange
    ? { label: 'Over range', tone: 'danger' }
    : { label: 'Live', tone: 'go' };

  return (
    <PanelCard
      title="Power"
      testId="power-card"
      className={anyOverRange ? 'card-aura-danger' : undefined}
      badge={<StatusPill label={badge.label} tone={badge.tone} dot />}
    >
      <div className="power-rails-body">
        <RailRow
          label="CDI Supply"
          volts={cdiVolts}
          overRange={cdiVoltsOverRange}
          lowest10s={cdiVoltsLowest10s}
          testId="power-cdi-volts"
        />
        <div className="power-rail-divider" />
        <RailRow
          label="Servo Supply"
          volts={servoVolts}
          overRange={servoVoltsOverRange}
          lowest10s={servoVoltsLowest10s}
          testId="power-servo-volts"
        />
      </div>
    </PanelCard>
  );
};
