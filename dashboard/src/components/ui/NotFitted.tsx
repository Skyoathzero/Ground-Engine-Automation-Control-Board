import React from 'react';
import { PanelCard } from './PanelCard';
import { StatusPill } from './StatusPill';

export interface NotFittedProps {
  title: string;
  sensor: string;
  testId: string;
}

export const NotFitted: React.FC<NotFittedProps> = ({ title, sensor, testId }) => (
  <PanelCard title={title} testId={testId} badge={<StatusPill label="Not fitted" tone="neutral" />}>
    <div className="not-fitted-body">
      <span className="not-fitted-mark num">--</span>
      <span className="muted-label">No {sensor} sensor on this stand</span>
    </div>
  </PanelCard>
);
