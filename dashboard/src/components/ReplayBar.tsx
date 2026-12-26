import React from 'react';
import { Download, Pause, Play, RefreshCw, SkipBack, SkipForward } from 'lucide-react';
import type { LoadedSession } from '../telemetry/standTransport';
import type { SessionSummary } from '../telemetry/telemetryTypes';

export interface ReplayBarProps {
  sessions: SessionSummary[];
  loadedSession: LoadedSession | null;
  replayIndex: number;
  playing: boolean;
  speed: number;
  loading: boolean;
  onRefresh: () => void;
  onSelectSession: (sessionId: string) => void;
  onSeek: (index: number) => void;
  onTogglePlay: () => void;
  onSetSpeed: (speed: number) => void;
  onStepSeconds: (deltaSeconds: number) => void;
}

const SPEEDS = [0.5, 1, 2, 4];

function formatSessionClock(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

function formatSessionOption(item: SessionSummary): string {
  const started = item.started_at_ms
    ? new Date(item.started_at_ms).toLocaleString([], {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : item.id;
  const tag = item.active ? ' [LIVE REC]' : '';
  return `${started}${tag} · ${formatSessionClock(item.duration_s)} · Peak ${item.peak_rpm} RPM · ${item.fuel_used_ml} mL`;
}

export const ReplayBar: React.FC<ReplayBarProps> = ({
  sessions,
  loadedSession,
  replayIndex,
  playing,
  speed,
  loading,
  onRefresh,
  onSelectSession,
  onSeek,
  onTogglePlay,
  onSetSpeed,
  onStepSeconds,
}) => {
  const totalFrames = loadedSession?.frames.length ?? 0;
  const currentFrame = loadedSession?.frames[replayIndex] ?? null;
  const totalSec = loadedSession ? loadedSession.summary.duration_s : 0;
  const currentSec = currentFrame ? currentFrame.t_ms / 1000 : 0;

  return (
    <div className="replay-bar" data-testid="replay-bar">
      <div className="replay-group">
        <span className="replay-tag">REPLAY</span>
        <select
          className="replay-select"
          value={loadedSession?.id ?? ''}
          onChange={(e) => {
            if (e.target.value) onSelectSession(e.target.value);
          }}
          disabled={loading || sessions.length === 0}
          aria-label="Recorded sessions"
        >
          {sessions.length === 0 ? (
            <option value="">No recorded sessions yet</option>
          ) : (
            sessions.map((item) => (
              <option key={item.id} value={item.id}>
                {formatSessionOption(item)}
              </option>
            ))
          )}
        </select>
        <button
          type="button"
          className="replay-icon-btn"
          onClick={onRefresh}
          title="Refresh session list"
          aria-label="Refresh session list"
        >
          <RefreshCw size={15} />
        </button>
      </div>

      <div className="replay-transport">
        <button
          type="button"
          className="replay-icon-btn"
          onClick={() => onStepSeconds(-5)}
          disabled={totalFrames === 0}
          title="Back 5s"
          aria-label="Back 5 seconds"
        >
          <SkipBack size={15} />
        </button>
        <button
          type="button"
          className="replay-play-btn"
          onClick={onTogglePlay}
          disabled={totalFrames === 0}
          aria-label={playing ? 'Pause replay' : 'Play replay'}
        >
          {playing ? <Pause size={15} /> : <Play size={15} />}
          <span>{playing ? 'Pause' : 'Play'}</span>
        </button>
        <button
          type="button"
          className="replay-icon-btn"
          onClick={() => onStepSeconds(5)}
          disabled={totalFrames === 0}
          title="Forward 5s"
          aria-label="Forward 5 seconds"
        >
          <SkipForward size={15} />
        </button>

        <input
          type="range"
          className="replay-scrubber"
          min={0}
          max={Math.max(0, totalFrames - 1)}
          value={Math.min(replayIndex, Math.max(0, totalFrames - 1))}
          disabled={totalFrames <= 1}
          onChange={(e) => onSeek(Number(e.target.value))}
          aria-label="Session timeline"
        />
        <span className="replay-clock num">
          {formatSessionClock(currentSec)} / {formatSessionClock(totalSec)}
        </span>
      </div>

      <div className="replay-group">
        <div className="replay-speeds">
          {SPEEDS.map((s) => (
            <button
              key={s}
              type="button"
              className={speed === s ? 'replay-speed-btn active' : 'replay-speed-btn'}
              onClick={() => onSetSpeed(s)}
            >
              {s}×
            </button>
          ))}
        </div>
        {loadedSession && (
          <a
            className="replay-csv-link"
            href={`/sessions/${encodeURIComponent(loadedSession.id)}.csv`}
            download={`${loadedSession.id}.csv`}
          >
            <Download size={14} />
            <span>CSV</span>
          </a>
        )}
      </div>
    </div>
  );
};
