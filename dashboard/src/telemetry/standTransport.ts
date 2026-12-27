import {
  DEFAULT_THRESHOLDS,
  type CommandAck,
  type EnginePhase,
  type EspTelemetryTransport,
  type FuelFlowSensorState,
  type FuelState,
  type SessionSummary,
  type StandLink,
  type TelemetryCommand,
  type TelemetrySnapshot,
  type TemperatureFault,
} from './telemetryTypes';

const STATE_PATH = '/state';
const COMMAND_PATH = '/command';
const COMMAND_HEADER = 'X-Stand';
const POLL_INTERVAL_MS = 150;
const STATE_TIMEOUT_MS = 1000;
const ORDER_TIMEOUT_MS = 700;
const CRANK_BEAT_MS = 200;
const THROTTLE_ECHO_HOLD_MS = 900;
const VOLTAGE_LOW_WINDOW_MS = 10_000;
const WIDE_OPEN_PERCENT = 85;
const IDLE_PERCENT = 8;
const DEFAULT_IDLE_US = 1000;
const DEFAULT_MAX_US = 2000;

interface TimedValue {
  atMs: number;
  value: number;
}

class RollingLow {
  private samples: TimedValue[] = [];

  record(value: number, nowMs: number): number {
    const cutoff = nowMs - VOLTAGE_LOW_WINDOW_MS;
    this.samples = this.samples.filter((sample) => sample.atMs >= cutoff);
    this.samples.push({ atMs: nowMs, value });
    return this.minimum() ?? value;
  }

  lowest(nowMs: number, fallback: number): number {
    const cutoff = nowMs - VOLTAGE_LOW_WINDOW_MS;
    this.samples = this.samples.filter((sample) => sample.atMs >= cutoff);
    return this.minimum() ?? fallback;
  }

  clear(): void {
    this.samples = [];
  }

  private minimum(): number | null {
    if (this.samples.length === 0) return null;
    let lowest = this.samples[0].value;
    for (let index = 1; index < this.samples.length; index += 1) {
      if (this.samples[index].value < lowest) lowest = this.samples[index].value;
    }
    return lowest;
  }
}

export interface StandSessionInfo {
  session_id: string | null;
  recording: boolean;
  enabled?: boolean;
  duration_s: number;
  samples: number;
}
export interface StandView {
  status_count: number;
  board: 'connected' | 'silent' | 'missing';
  edge_alive: boolean;
  edge_heard: boolean;
  rpm: number;
  engine: string;
  pulses: number;
  ignition: boolean;
  starter: string;
  throttle_us: number;
  throttle_percent: number;
  idle_us: number;
  max_us: number;
  throttle_latched: boolean;
  starter_locked: boolean;
  outputs_enabled: boolean;
  rpm_guard: boolean;
  temp_state: string;
  temp_celsius: number | null;
  temp_raw_celsius?: number | null;
  cdi_volts_state: 'off' | 'ok' | 'over';
  cdi_volts: number | null;
  servo_volts_state: 'off' | 'ok' | 'over';
  servo_volts: number | null;
  wind_state: 'off' | 'ok';
  wind_m_s: number | null;
  fuel_state: 'off' | 'silent' | 'uncalibrated' | 'ok';
  fuel_grams: number | null;
  fuel_percent: number | null;
  fuel_flow_g_min: number | null;
  fuel_flow_l_h: number | null;
  flow_state: 'off' | 'uncalibrated' | 'ok';
  flow_ml_min: number | null;
  flow_used_ml: number | null;
  flow_l_h: number | null;
  inputs_on: boolean;
  rocker: boolean;
  ignition_wanted: boolean;
  starter_button: boolean;
  screen_hold: boolean;
  knob: string;
  knob_us: number;
  knob_mv?: number;
  knob_armed?: boolean;
  turning_seconds: number;
  session?: StandSessionInfo | null;
  notice: string | null;
}

export interface RecordedFrame {
  ts_ms: number;
  t_ms: number;
  view: StandView;
}

export interface LoadedSession {
  id: string;
  summary: SessionSummary;
  frames: RecordedFrame[];
}
type StandOrder =
  | { type: 'stop' }
  | { type: 'reset' }
  | { type: 'recording'; on: boolean }
  | { type: 'enable_inputs' }
  | { type: 'ignition'; on: boolean }
  | { type: 'crank'; held: boolean }
  | { type: 'throttle'; us: number }
  | { type: 'relay_check' };
const ACCEPTED: CommandAck = { accepted: true, reason: 'Sent' };

async function readStand(): Promise<StandView | null> {
  try {
    const response = await fetch(STATE_PATH, {
      cache: 'no-store',
      signal: AbortSignal.timeout(STATE_TIMEOUT_MS),
    });
    if (!response.ok) return null;
    const view = (await response.json()) as Partial<StandView>;
    return typeof view.status_count === 'number' ? (view as StandView) : null;
  } catch {
    return null;
  }
}

async function postOrder(order: StandOrder): Promise<void> {
  try {
    await fetch(COMMAND_PATH, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', [COMMAND_HEADER]: '1' },
      body: JSON.stringify({ ...order, at: Date.now() }),
      keepalive: true,
      signal: AbortSignal.timeout(ORDER_TIMEOUT_MS),
    });
  } catch {
    return;
  }
}

export function stopStandNow(): void {
  void postOrder({ type: 'stop' });
}

export async function standIsReachable(): Promise<boolean> {
  return (await readStand()) !== null;
}

export async function fetchSessions(): Promise<SessionSummary[]> {
  try {
    const response = await fetch('/sessions', {
      cache: 'no-store',
      signal: AbortSignal.timeout(2000),
    });
    if (!response.ok) return [];
    const data = (await response.json()) as { sessions?: SessionSummary[] };
    return Array.isArray(data.sessions) ? data.sessions : [];
  } catch {
    return [];
  }
}

export async function fetchSession(sessionId: string): Promise<LoadedSession | null> {
  try {
    const response = await fetch(`/sessions/${encodeURIComponent(sessionId)}`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) return null;
    const data = (await response.json()) as LoadedSession;
    return data && Array.isArray(data.frames) ? data : null;
  } catch {
    return null;
  }
}

export function standViewToReplaySnapshot(
  frame: RecordedFrame,
  peakRpmSoFar: number
): TelemetrySnapshot {
  const view = frame.view;
  const idleUs = view.idle_us ?? DEFAULT_IDLE_US;
  const maxUs = view.max_us ?? DEFAULT_MAX_US;
  const edgeKnown = view.edge_heard;
  const rpm = edgeKnown ? view.rpm : 0;
  const cdiVoltsOverRange = edgeKnown && view.cdi_volts_state === 'over';
  const cdiVolts = edgeKnown && view.cdi_volts_state === 'ok' ? (view.cdi_volts ?? null) : null;
  const servoVoltsOverRange = edgeKnown && view.servo_volts_state === 'over';
  const servoVolts = edgeKnown && view.servo_volts_state === 'ok' ? (view.servo_volts ?? null) : null;
  const windSpeedKmh =
    edgeKnown && view.wind_state === 'ok' && view.wind_m_s !== null && view.wind_m_s !== undefined
      ? view.wind_m_s * 3.6
      : null;
  const fuelFlowSensorState: FuelFlowSensorState = edgeKnown ? flowSensorStateOf(view) : 'OFF';
  const fuelFlowSensorMlPerMin = fuelFlowSensorState === 'OK' ? (view.flow_ml_min ?? null) : null;
  const fuelUsedMillilitres = fuelFlowSensorState === 'OK' ? (view.flow_used_ml ?? null) : null;
  const sensorFlowLitresPerHour = fuelFlowSensorState === 'OK' ? (view.flow_l_h ?? null) : null;
  const fuelState: FuelState = edgeKnown ? fuelStateOf(view) : 'OFF';
  const fuelGrams = fuelState === 'OK' ? (view.fuel_grams ?? null) : null;
  const fuelPercent = fuelState === 'OK' ? (view.fuel_percent ?? null) : null;
  const fuelFlowGramsPerMinute = fuelState === 'OK' ? (view.fuel_flow_g_min ?? null) : null;
  const scaleFlowLitresPerHour = fuelState === 'OK' ? (view.fuel_flow_l_h ?? null) : null;
  const fuelFlowLitresPerHour =
    fuelFlowSensorState === 'OK' ? sensorFlowLitresPerHour : scaleFlowLitresPerHour;
  const link = linkOf(view);

  return {
    timestampMs: frame.ts_ms,
    source: 'REPLAY',
    stand: {
      link,
      edgeHeard: view.edge_heard,
      physicalControlsOn: view.inputs_on,
      rockerAtOn: view.rocker,
      ignitionWanted: view.ignition_wanted,
      starterButtonDown: view.starter_button,
      knobStatus: view.knob === 'idle' || view.knob === 'open' ? view.knob : 'none',
      knobMv: view.knob_mv ?? 0,
      knobArmed: view.knob_armed ?? false,
      outputsEnabled: view.outputs_enabled,
      rpmProtectionOn: view.rpm_guard,
      rpmPulses: view.pulses,
      throttleLatched: view.throttle_latched,
      starterLocked: view.starter_locked,
      notice: view.notice ?? null,
      session: null,
    },
    heartbeatMs: 0,
    enginePhase: edgeKnown ? phaseOf(view) : 'STOPPED',
    runTimeSeconds: view.turning_seconds ?? 0,
    speedKmh: null,
    speedKnots: null,
    rpm,
    rawRpm: rpm,
    hallRpm: rpm,
    peakRpm: Math.max(peakRpmSoFar, rpm),
    ...temperatureReading(view),
    temperatureTrendCPerSec: 0,
    throttlePercent: view.throttle_percent ?? 0,
    throttleUs: view.throttle_us ?? idleUs,
    knobUs: view.inputs_on && view.knob !== 'none' ? view.knob_us : idleUs,
    knobIdleUs: idleUs,
    throttleMaxUs: maxUs,
    throttleAuthority: 'HW_KNOB',
    cdiVolts,
    cdiVoltsOverRange,
    cdiVoltsLowest10s: cdiVolts,
    servoVolts,
    servoVoltsOverRange,
    servoVoltsLowest10s: servoVolts,
    fuelPercent,
    fuelGrams,
    fuelState,
    fuelFlowLitresPerHour,
    fuelFlowGramsPerMinute,
    fuelFlowSensorState,
    fuelFlowSensorMlPerMin,
    fuelUsedMillilitres,
    windSpeedKmh,
    windDirectionDegrees: null,
    gps: null,
    interlocks: {
      edgeLinkOnline: link === 'OK',
      knobAtIdle: view.throttle_us <= idleUs,
      armed: false,
      ignitionOn: edgeKnown && view.ignition,
      starterCranking: edgeKnown && view.starter !== 'off',
      estopLatched: false,
      buttonACdi: view.rocker ? 'DOWN' : 'up',
      buttonBStarter: view.starter_button ? 'DOWN' : 'up',
    },
  };
}

function linkOf(view: StandView | null): StandLink {
  if (view === null) return 'PANEL_STOPPED';
  if (view.board === 'missing') return 'BOARD_UNPLUGGED';
  if (view.board === 'silent') return 'BOARD_SILENT';
  return view.edge_alive ? 'OK' : 'EDGE_SILENT';
}

function phaseOf(view: StandView): EnginePhase {
  if (view.starter !== 'off') return 'CRANKING';
  const caught = view.engine === 'running' || view.engine === 'overspeed';
  if (caught && view.ignition) {
    if (view.throttle_percent >= WIDE_OPEN_PERCENT) return 'WOT';
    return view.throttle_percent <= IDLE_PERCENT ? 'IDLE' : 'RUNNING';
  }
  return view.rpm > 0 ? 'TURNING' : 'STOPPED';
}

function temperatureReading(view: StandView | null) {
  const connected = view?.edge_heard && linkOf(view) === 'OK';
  const state = connected ? view.temp_state : 'none';
  const rawTemperatureC = connected && state !== 'stale' && state !== 'open'
    ? (view.temp_raw_celsius ?? view.temp_celsius) : null;
  const temperatureC = state === 'ok' && view?.temp_raw_celsius !== undefined &&
    view.temp_celsius !== null && view.temp_celsius > 0 ? view.temp_celsius : null;
  let temperatureFault: TemperatureFault;
  if (state === 'open') temperatureFault = 'OPEN_PROBE';
  else if (state === 'zero' || state === 'invalid' || rawTemperatureC === 0) temperatureFault = 'INVALID_READING';
  else if (state === 'unstable') temperatureFault = 'UNSTABLE';
  else if (state === 'checking') temperatureFault = 'CHECKING';
  else if (rawTemperatureC === null) temperatureFault = 'NO_READING';
  else if (temperatureC === null) temperatureFault = 'RAW_ONLY';
  else if (temperatureC >= DEFAULT_THRESHOLDS.tempCritC) temperatureFault = 'OVERHEAT';
  else if (temperatureC >= DEFAULT_THRESHOLDS.tempWarnC) temperatureFault = 'WARN_HIGH';
  else temperatureFault = 'NOMINAL';
  return { temperatureC, rawTemperatureC, temperatureFault };
}

function fuelStateOf(view: StandView): FuelState {
  if (view.fuel_state === 'ok') return 'OK';
  if (view.fuel_state === 'silent') return 'NO_READING';
  if (view.fuel_state === 'uncalibrated') return 'UNCALIBRATED';
  return 'OFF';
}

function flowSensorStateOf(view: StandView): FuelFlowSensorState {
  if (view.flow_state === 'ok') return 'OK';
  if (view.flow_state === 'uncalibrated') return 'UNCALIBRATED';
  return 'OFF';
}

export class StandTransport implements EspTelemetryTransport {
  readonly source = 'ESP32' as const;

  private onSnapshot: ((snapshot: TelemetrySnapshot) => void) | null = null;
  private pollTimer: number | null = null;
  private crankTimer: number | null = null;
  private polling = false;
  private sending = false;
  private orders: StandOrder[] = [];
  private lastView: StandView | null = null;
  private lastHeardMs = performance.now();
  private peakRpm = 0;
  private echoThrottleUs = 0;
  private echoThrottleUntilMs = 0;
  private lastTemperatureC: number | null = null;
  private lastTemperatureMs = 0;
  private temperatureTrendCPerSec = 0;
  private cdiLow = new RollingLow();
  private servoLow = new RollingLow();

  private readonly letGoWhenHidden = () => {
    if (document.hidden) this.endCrank();
  };
  private readonly letGoOnBlur = () => this.endCrank();

  start(onSnapshot: (snapshot: TelemetrySnapshot) => void): void {
    this.stop();
    this.onSnapshot = onSnapshot;
    this.lastView = null;
    this.cdiLow.clear();
    this.servoLow.clear();
    onSnapshot(this.toSnapshot(null));
    this.pollTimer = window.setInterval(() => void this.poll(), POLL_INTERVAL_MS);
    document.addEventListener('visibilitychange', this.letGoWhenHidden);
    window.addEventListener('blur', this.letGoOnBlur);
    void this.poll();
  }

  stop(): void {
    this.endCrank();
    if (this.pollTimer !== null) {
      window.clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
    document.removeEventListener('visibilitychange', this.letGoWhenHidden);
    window.removeEventListener('blur', this.letGoOnBlur);
    this.onSnapshot = null;
  }

  sendCommand(command: TelemetryCommand): CommandAck {
    switch (command.type) {
      case 'ESTOP':
        this.orders = [];
        if (this.crankTimer !== null) {
          window.clearInterval(this.crankTimer);
          this.crankTimer = null;
        }
        this.echoThrottleUntilMs = 0;
        stopStandNow();
        return { accepted: true, reason: 'Stop sent' };

      case 'CLEAR_ESTOP':
      case 'SET_ARMED':
        return { accepted: true, reason: 'The stand needs no unlock' };

      case 'RESET_STAND':
        this.orders = [];
        if (this.crankTimer !== null) {
          window.clearInterval(this.crankTimer);
          this.crankTimer = null;
        }
        this.peakRpm = 0;
        this.echoThrottleUntilMs = 0;
        this.cdiLow.clear();
        this.servoLow.clear();
        this.queue({ type: 'reset' });
        return { accepted: true, reason: 'Reset to initial state' };

      case 'SET_RECORDING':
        this.queue({ type: 'recording', on: command.on });
        return { accepted: true, reason: command.on ? 'Recording started' : 'Recording stopped' };

      case 'ENABLE_INPUTS':
        this.queue({ type: 'enable_inputs' });
        return { accepted: true, reason: 'Enabling physical inputs' };

      case 'SET_IGNITION':
        this.queue({ type: 'ignition', on: command.on });
        return ACCEPTED;

      case 'SET_STARTER':
        if (command.active) this.beginCrank();
        else this.endCrank();
        return ACCEPTED;

      case 'SET_THROTTLE_US':
        this.echoThrottleUs = Math.round(command.microseconds);
        this.echoThrottleUntilMs = performance.now() + THROTTLE_ECHO_HOLD_MS;
        this.orders = this.orders.filter((order) => order.type !== 'throttle');
        this.queue({ type: 'throttle', us: this.echoThrottleUs });
        return ACCEPTED;

      case 'ENABLE_OUTPUTS':
        this.queue({ type: 'relay_check' });
        return ACCEPTED;

      case 'RESET_PEAK_RPM':
        this.peakRpm = this.lastView?.rpm ?? 0;
        this.onSnapshot?.(this.toSnapshot(this.lastView));
        return { accepted: true, reason: 'Peak RPM reset' };
      case 'SET_THROTTLE_AUTHORITY':
        return { accepted: false, reason: 'The knob and the screen both work' };

      case 'SET_SIM_KNOB_US':
        return { accepted: false, reason: 'Turn the real knob' };

      case 'RAW_SERIAL':
        return { accepted: false, reason: 'Type board commands in the terminal panel' };
    }
  }

  private beginCrank(): void {
    if (this.crankTimer !== null) return;
    this.queue({ type: 'crank', held: true });
    this.crankTimer = window.setInterval(() => {
      const beatWaiting = this.orders.some((order) => order.type === 'crank' && order.held);
      if (!beatWaiting) this.queue({ type: 'crank', held: true });
    }, CRANK_BEAT_MS);
  }

  private endCrank(): void {
    if (this.crankTimer === null) return;
    window.clearInterval(this.crankTimer);
    this.crankTimer = null;
    this.orders = this.orders.filter((order) => order.type !== 'crank');
    this.queue({ type: 'crank', held: false });
  }

  private queue(order: StandOrder): void {
    this.orders.push(order);
    void this.sendWaitingOrders();
  }

  private async sendWaitingOrders(): Promise<void> {
    if (this.sending) return;
    this.sending = true;
    while (this.orders.length > 0) {
      const next = this.orders.shift();
      if (next) await postOrder(next);
    }
    this.sending = false;
  }

  private async poll(): Promise<void> {
    if (this.polling) return;
    this.polling = true;
    const view = await readStand();
    this.polling = false;
    if (view !== null) {
      this.lastView = view;
      this.lastHeardMs = performance.now();
    }
    this.onSnapshot?.(this.toSnapshot(view));
  }

  private trackTemperature(celsius: number | null): void {
    const now = performance.now();
    if (celsius === null) {
      this.lastTemperatureC = null;
      this.temperatureTrendCPerSec = 0;
      return;
    }
    const elapsedSeconds = (now - this.lastTemperatureMs) / 1000;
    if (this.lastTemperatureC !== null && elapsedSeconds >= 1) {
      this.temperatureTrendCPerSec = (celsius - this.lastTemperatureC) / elapsedSeconds;
    }
    if (this.lastTemperatureC === null || elapsedSeconds >= 1) {
      this.lastTemperatureC = celsius;
      this.lastTemperatureMs = now;
    }
  }

  private toSnapshot(fresh: StandView | null): TelemetrySnapshot {
    const view = fresh ?? this.lastView;
    const link = linkOf(fresh);
    const linked = link === 'OK';
    const idleUs = view?.idle_us ?? DEFAULT_IDLE_US;
    const maxUs = view?.max_us ?? DEFAULT_MAX_US;
    const edgeKnown = view !== null && view.edge_heard;
    const echoing = performance.now() < this.echoThrottleUntilMs;
    const throttleUs = echoing ? this.echoThrottleUs : view?.throttle_us ?? idleUs;
    const throttlePercent = echoing
      ? Math.max(0, Math.min(100, ((throttleUs - idleUs) / Math.max(1, maxUs - idleUs)) * 100))
      : view?.throttle_percent ?? 0;
    const rpm = edgeKnown ? view.rpm : 0;
    const temperature = temperatureReading(fresh);
    const nowMs = performance.now();
    const cdiVoltsOverRange = edgeKnown && view.cdi_volts_state === 'over';
    const cdiVolts = edgeKnown && view.cdi_volts_state === 'ok' ? (view.cdi_volts ?? null) : null;
    let cdiVoltsLowest10s: number | null = null;
    if (cdiVolts === null) {
      this.cdiLow.clear();
    } else {
      cdiVoltsLowest10s =
        fresh !== null ? this.cdiLow.record(cdiVolts, nowMs) : this.cdiLow.lowest(nowMs, cdiVolts);
    }
    const servoVoltsOverRange = edgeKnown && view.servo_volts_state === 'over';
    const servoVolts =
      edgeKnown && view.servo_volts_state === 'ok' ? (view.servo_volts ?? null) : null;
    let servoVoltsLowest10s: number | null = null;
    if (servoVolts === null) {
      this.servoLow.clear();
    } else {
      servoVoltsLowest10s =
        fresh !== null
          ? this.servoLow.record(servoVolts, nowMs)
          : this.servoLow.lowest(nowMs, servoVolts);
    }
    const windSpeedKmh =
      edgeKnown && view.wind_state === 'ok' && view.wind_m_s !== null && view.wind_m_s !== undefined
        ? view.wind_m_s * 3.6
        : null;
    const fuelFlowSensorState: FuelFlowSensorState = edgeKnown ? flowSensorStateOf(view) : 'OFF';
    const fuelFlowSensorMlPerMin =
      fuelFlowSensorState === 'OK' ? (view?.flow_ml_min ?? null) : null;
    const fuelUsedMillilitres =
      fuelFlowSensorState === 'OK' ? (view?.flow_used_ml ?? null) : null;
    const sensorFlowLitresPerHour =
      fuelFlowSensorState === 'OK' ? (view?.flow_l_h ?? null) : null;
    const fuelState: FuelState = edgeKnown ? fuelStateOf(view) : 'OFF';
    const fuelGrams = fuelState === 'OK' ? (view?.fuel_grams ?? null) : null;
    const fuelPercent = fuelState === 'OK' ? (view?.fuel_percent ?? null) : null;
    const fuelFlowGramsPerMinute = fuelState === 'OK' ? (view?.fuel_flow_g_min ?? null) : null;
    const scaleFlowLitresPerHour = fuelState === 'OK' ? (view?.fuel_flow_l_h ?? null) : null;
    const fuelFlowLitresPerHour =
      fuelFlowSensorState === 'OK' ? sensorFlowLitresPerHour : scaleFlowLitresPerHour;
    this.peakRpm = Math.max(this.peakRpm, rpm);
    this.trackTemperature(temperature.temperatureC);

    return {
      timestampMs: Date.now(),
      source: 'ESP32',
      stand: {
        link,
        edgeHeard: view?.edge_heard ?? false,
        physicalControlsOn: view?.inputs_on ?? false,
        rockerAtOn: view?.rocker ?? false,
        ignitionWanted: view?.ignition_wanted ?? false,
        starterButtonDown: view?.starter_button ?? false,
        knobStatus: view?.knob === 'idle' || view?.knob === 'open' ? view.knob : 'none',
        knobMv: view?.knob_mv ?? 0,
        knobArmed: view?.knob_armed ?? false,
        outputsEnabled: view?.outputs_enabled ?? false,
        rpmProtectionOn: view?.rpm_guard ?? false,
        rpmPulses: view?.pulses ?? 0,
        throttleLatched: view?.throttle_latched ?? false,
        starterLocked: view?.starter_locked ?? false,
        notice: fresh?.notice ?? null,
        session: view?.session
          ? {
              sessionId: view.session.session_id,
              recording: view.session.recording,
              enabled: view.session.enabled ?? view.session.recording,
              durationSeconds: view.session.duration_s,
              samples: view.session.samples,
            }
          : null,
      },
      heartbeatMs: Math.round(nowMs - this.lastHeardMs),
      enginePhase: edgeKnown ? phaseOf(view) : 'STOPPED',
      runTimeSeconds: view?.turning_seconds ?? 0,
      speedKmh: null,
      speedKnots: null,
      rpm,
      rawRpm: rpm,
      hallRpm: rpm,
      peakRpm: this.peakRpm,
      ...temperature,
      temperatureTrendCPerSec: this.temperatureTrendCPerSec,
      throttlePercent,
      throttleUs,
      knobUs: view !== null && view.inputs_on && view.knob !== 'none' ? view.knob_us : idleUs,
      knobIdleUs: idleUs,
      throttleMaxUs: maxUs,
      throttleAuthority: 'HW_KNOB',
      cdiVolts,
      cdiVoltsOverRange,
      cdiVoltsLowest10s,
      servoVolts,
      servoVoltsOverRange,
      servoVoltsLowest10s,
      fuelPercent,
      fuelGrams,
      fuelState,
      fuelFlowLitresPerHour,
      fuelFlowGramsPerMinute,
      fuelFlowSensorState,
      fuelFlowSensorMlPerMin,
      fuelUsedMillilitres,
      windSpeedKmh,
      windDirectionDegrees: null,
      gps: null,
      interlocks: {
        edgeLinkOnline: linked,
        knobAtIdle: view === null || view.throttle_us <= idleUs,
        armed: linked,
        ignitionOn: edgeKnown && view.ignition,
        starterCranking: edgeKnown && view.starter !== 'off',
        estopLatched: false,
        buttonACdi: view?.rocker ? 'DOWN' : 'up',
        buttonBStarter: view?.starter_button ? 'DOWN' : 'up',
      },
    };
  }
}
